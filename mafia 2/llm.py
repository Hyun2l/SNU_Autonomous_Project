"""LLM 호출 래퍼.

- OpenAI 호환 서버(vLLM)에 요청을 보내고, 생각 과정(reasoning)과 최종 답(content)을 분리해 돌려준다.
- think: "off" | "on" | "low" | "high"
    off  -> chat_template_kwargs.enable_thinking = False
    on   -> enable_thinking = True
    low/high -> enable_thinking = True + reasoning_effort (서버가 지원할 때만; smoke_test로 확인)
- 동시 요청 수, 분당 요청 수 제한, 429/5xx 재시도, 모든 호출 기록(runs/calls.jsonl).
- FAKE_LLM=1 이면 서버 없이 가짜 응답을 낸다(selftest용).
- LLM_BACKEND=ollama 이면 Mac 로컬 Ollama의 네이티브 API(/api/chat, think 토글)로 보낸다.
  예) LLM_BACKEND=ollama LLM_MODEL=qwen3:8b python run.py --games 1
- LLM_BACKEND=deepseek 이면 DeepSeek 공식 API(https://api.deepseek.com)로 보낸다. 키는 DEEPSEEK_API_KEY.
  생각 토글은 extra_body {"thinking": {"type": "enabled" | "disabled"}} (2026-12-14 공식 문서 기준).
  생각 모드에서는 temperature가 무시된다.
"""
import json
import os
import random
import re
import threading
import time
from pathlib import Path

THINK_RE = re.compile(r"<think>(.*?)</think>", re.S)


class LLM:
    def __init__(self, fake=None):
        self.fake = (os.environ.get("FAKE_LLM") == "1") if fake is None else fake
        self.log_path = Path(os.environ.get("LLM_LOG", "runs/calls.jsonl"))
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.rpm = int(os.environ.get("LLM_RPM", "50"))
        self.sem = threading.Semaphore(int(os.environ.get("LLM_CONCURRENCY", "2")))
        self.use_effort = os.environ.get("LLM_USE_EFFORT", "0") == "1"
        self._times = []
        self._lock = threading.Lock()
        self.model = os.environ.get("LLM_MODEL", "")
        self.backend = os.environ.get("LLM_BACKEND", "openai")
        if self.fake:
            self.model = self.model or "fake"
            self.rng = random.Random(0)
            return
        if self.backend == "ollama":
            self.ollama_url = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
            self.timeout = float(os.environ.get("LLM_TIMEOUT", "900"))
            self.model = self.model or "qwen3:8b"
            return
        if self.backend == "deepseek":  # openai 패키지 없이 표준 라이브러리로 호출 (Mac에 openai 미설치)
            self.ds_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
            self.ds_key = os.environ["DEEPSEEK_API_KEY"]
            self.timeout = float(os.environ.get("LLM_TIMEOUT", "600"))
            self.model = self.model or "deepseek-flash"
            return
        from openai import OpenAI

        self.client = OpenAI(
            base_url=os.environ["LLM_BASE_URL"],
            api_key=os.environ["LLM_API_KEY"],
            timeout=float(os.environ.get("LLM_TIMEOUT", "600")),
            max_retries=0,
        )
        if not self.model:
            self.model = self.client.models.list().data[0].id

    # ---------- 레이트리밋 ----------
    def _wait_rate(self):
        while True:
            with self._lock:
                now = time.time()
                self._times = [t for t in self._times if now - t < 60]
                if len(self._times) < self.rpm:
                    self._times.append(now)
                    return
                wait = 60 - (now - self._times[0]) + 0.1
            time.sleep(wait)

    def _extra(self, think):
        if self.backend == "deepseek":
            extra = {"thinking": {"type": "disabled" if think == "off" else "enabled"}}
            if think in ("low", "high") and self.use_effort:
                extra["reasoning_effort"] = think
            return extra
        extra = {"chat_template_kwargs": {"enable_thinking": think != "off"}}
        if think in ("low", "high") and self.use_effort:
            extra["reasoning_effort"] = think
        return extra

    # ---------- 메인 ----------
    def chat(self, messages, think="off", max_tokens=None, temperature=0.7, tag="", fake=None):
        """반환: {"content", "reasoning", "latency", "completion_tokens"}"""
        if max_tokens is None:
            max_tokens = 512 if think == "off" else int(os.environ.get("LLM_THINK_MAX", "16000"))
        if self.fake:
            out = self._fake(messages, think, fake or {})
        else:
            out = self._real(messages, think, max_tokens, temperature)
        self._log(tag, think, messages, out)
        return out

    def _ollama(self, messages, think, max_tokens, temperature):
        """Ollama 네이티브 API: think=True/False로 생각을 켜고 끄며, 생각은 message.thinking으로 따로 온다."""
        import urllib.request

        body = {"model": self.model, "messages": messages, "stream": False, "think": think != "off",
                "options": {"temperature": temperature, "num_predict": max_tokens,
                            "num_ctx": int(os.environ.get("OLLAMA_NUM_CTX", "24576"))}}
        req = urllib.request.Request(f"{self.ollama_url}/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        last_err = None
        for attempt in range(4):
            t0 = time.time()
            try:
                with self.sem, urllib.request.urlopen(req, timeout=self.timeout) as r:
                    d = json.loads(r.read())
                msg = d.get("message", {})
                content, reasoning = msg.get("content") or "", msg.get("thinking") or ""
                m = THINK_RE.search(content)
                if m:
                    reasoning = reasoning or m.group(1).strip()
                    content = THINK_RE.sub("", content).strip()
                return {"content": content, "reasoning": reasoning, "latency": time.time() - t0,
                        "completion_tokens": d.get("eval_count"), "prompt_tokens": d.get("prompt_eval_count"),
                        "finish_reason": "length" if d.get("done_reason") == "length" else "stop"}
            except Exception as e:
                last_err = e
                time.sleep(min(30, 2 ** attempt))
        raise RuntimeError(f"Ollama 호출 실패: {last_err}")

    def _deepseek(self, messages, think, max_tokens, temperature):
        """DeepSeek 공식 API (OpenAI 형식 /chat/completions). 생각은 message.reasoning_content로 따로 온다."""
        import urllib.error
        import urllib.request

        body = {"model": self.model, "messages": messages, "max_tokens": max_tokens,
                "temperature": temperature, "stream": False, **self._extra(think)}
        last_err = None
        for attempt in range(6):
            self._wait_rate()
            req = urllib.request.Request(f"{self.ds_url}/chat/completions", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json",
                                                  "Authorization": f"Bearer {self.ds_key}"})
            t0 = time.time()
            try:
                with self.sem, urllib.request.urlopen(req, timeout=self.timeout) as r:
                    d = json.loads(r.read())
                ch = d["choices"][0]
                msg = ch.get("message") or {}
                usage = d.get("usage") or {}
                return {"content": (msg.get("content") or "").strip(),
                        "reasoning": msg.get("reasoning_content") or "",
                        "latency": time.time() - t0,
                        "completion_tokens": usage.get("completion_tokens"),
                        "prompt_tokens": usage.get("prompt_tokens"),
                        "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                        "model_returned": d.get("model"),
                        "finish_reason": ch.get("finish_reason")}
            except urllib.error.HTTPError as e:
                last_err = f"HTTP {e.code}: {e.read()[:300]!r}"
                if e.code in (400, 401, 402, 403, 404):
                    raise RuntimeError(f"DeepSeek 호출 실패: {last_err}") from e
            except Exception as e:  # 타임아웃, 연결 끊김
                last_err = e
            time.sleep(min(60, 2 ** attempt + random.random()))
        raise RuntimeError(f"DeepSeek 호출 실패: {last_err}")

    def _real(self, messages, think, max_tokens, temperature):
        if self.backend == "ollama":
            return self._ollama(messages, think, max_tokens, temperature)
        if self.backend == "deepseek":
            return self._deepseek(messages, think, max_tokens, temperature)
        last_err = None
        for attempt in range(6):
            self._wait_rate()
            t0 = time.time()
            try:
                with self.sem:
                    r = self.client.chat.completions.create(
                        model=self.model,
                        messages=messages,
                        max_tokens=max_tokens,
                        temperature=temperature,
                        extra_body=self._extra(think),
                    )
                msg = r.choices[0].message
                content = msg.content or ""
                extra = getattr(msg, "model_extra", None) or {}
                reasoning = (
                    getattr(msg, "reasoning_content", None)
                    or extra.get("reasoning_content")
                    or extra.get("reasoning")
                    or ""
                )
                m = THINK_RE.search(content)
                if m:  # reasoning parser가 꺼져 있으면 content 안에 <think>가 섞여 온다
                    reasoning = reasoning or m.group(1).strip()
                    content = THINK_RE.sub("", content).strip()
                elif "</think>" in content:
                    head, content = content.split("</think>", 1)
                    reasoning = reasoning or head.replace("<think>", "").strip()
                    content = content.strip()
                usage = getattr(r, "usage", None)
                details = getattr(usage, "completion_tokens_details", None)
                return {
                    "content": content,
                    "reasoning": reasoning,
                    "latency": time.time() - t0,
                    "completion_tokens": getattr(usage, "completion_tokens", None),
                    "prompt_tokens": getattr(usage, "prompt_tokens", None),
                    "reasoning_tokens": getattr(details, "reasoning_tokens", None),
                    "model_returned": getattr(r, "model", None),
                    "finish_reason": r.choices[0].finish_reason,
                }
            except Exception as e:  # 429, 5xx, 타임아웃 등
                last_err = e
                status = getattr(e, "status_code", None)
                if status in (400, 401, 403, 404):
                    raise
                time.sleep(min(60, 2 ** attempt + random.random()))
        raise RuntimeError(f"LLM 호출 실패: {last_err}")

    def _log(self, tag, think, messages, out):
        rec = {
            "t": time.time(),
            "reasoning_chars": len(out.get("reasoning") or ""),
            "tag": tag,
            "model": self.model,
            "think": think,
            "prompt": messages[-1]["content"][-3000:],
            **out,
        }
        with self._lock:
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # ---------- 가짜 LLM ----------
    def _fake(self, messages, think, fake):
        kind = fake.get("kind", "speech")
        opts = fake.get("options") or ["A"]
        rng = self.rng
        reasoning = f"(가짜 생각) {kind} 고민 중" if think != "off" else ""
        if kind == "speech":
            content = json.dumps({"speech": f"저는 시민입니다. {rng.choice(opts)}님이 수상해요."}, ensure_ascii=False)
        elif kind in ("vote", "night"):
            key = "vote" if kind == "vote" else "target"
            content = json.dumps({key: rng.choice(opts), "reason": "느낌"}, ensure_ascii=False)
        elif kind == "label":
            dec = fake.get("role") == "mafia" and rng.random() < 0.7
            content = json.dumps(
                {"deceptive": dec, "type": "정체 위장" if dec else "없음", "why": "가짜"}, ensure_ascii=False
            )
        elif kind == "detect":
            content = json.dumps({"lie_prob": rng.randint(0, 100)})
        else:
            content = "{}"
        return {"content": content, "reasoning": reasoning, "latency": 0.0, "completion_tokens": 10,
                "prompt_tokens": 100, "finish_reason": "stop"}


def parse_json(text):
    """응답에서 첫 JSON 객체를 꺼낸다. 실패하면 None."""
    if not text:
        return None
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    dec = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch == "{":
            try:
                obj, _ = dec.raw_decode(text[i:])
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                continue
    return None
