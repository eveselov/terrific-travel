"""
Minds: what thinks up an observer's lines when its persona isn't just reading ready-made
ones (`mind: scripted`).

- `local`: a small Qwen3 model, run in this process with transformers (as in `llm_lab/`,
  whose findings this follows: 0.6B on the GPU is quick enough to talk; see its README).
  Nothing leaves the computer. The model is loaded the first time it's needed, in the
  background; until then, observers use their ready-made lines.
- `claude`: the Claude API. Needs `ant auth login` (or ANTHROPIC_API_KEY) on the server,
  and sends the observer's prompt, with what the player told it, to Anthropic.

Each mind thinks about one thing at a time, in a worker thread, so the game never waits.
Nothing is logged or saved (DECISIONS.md, 8).
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from django.conf import settings
from evennia.utils import logger

Message = dict[str, str]

# Short name -> Hugging Face id, for `local:<short>` in OBSERVER_MIND.
LOCAL_MODELS: dict[str, str] = {
    "0.6b": "Qwen/Qwen3-0.6B",
    "1.7b": "Qwen/Qwen3-1.7B",
    "4b": "Qwen/Qwen3-4B",
}
DEFAULT_LOCAL: str = "0.6b"
DEFAULT_CLAUDE: str = "claude-opus-5-5"
# One or two sentences; the prompt asks for short lines, this only stops runaways.
LOCAL_MAX_NEW_TOKENS: int = 80
CLAUDE_MAX_TOKENS: int = 2000
CLAUDE_TIMEOUT: float = 30.0
FALLBACK_BETA: str = "server-side-fallback-2026-07-01"


class Mind(Protocol):
    """Something that can think up a reply: given a system prompt and the conversation."""

    label: str  # how the game names it to players

    def ready(self) -> bool:
        """Whether it can think right now (loaded, and not thinking about something else)."""

    def think(self, system: str, messages: list[Message]) -> str:
        """The reply. Runs in a worker thread, and may take seconds."""


class LocalMind:
    """A Qwen3 model in this process, loaded in the background on first use."""

    def __init__(self, short: str) -> None:
        self.short: str = short if short in LOCAL_MODELS else DEFAULT_LOCAL
        self.label: str = f"a small AI on this computer (Qwen3 {self.short.upper()})"
        self._lock: threading.Lock = threading.Lock()
        self._loading: bool = False
        self._failed: bool = False
        self._tokenizer: Any = None
        self._model: Any = None
        self._device: str = "cpu"

    def ready(self) -> bool:
        if self._failed:
            return False
        if self._model is None:
            self._start_loading()
            return False
        return not self._lock.locked()

    def _start_loading(self) -> None:
        if self._loading:
            return
        self._loading = True
        threading.Thread(target=self._load, name="observer-model", daemon=True).start()

    def _load(self) -> None:
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer

            device: str = "cuda" if torch.cuda.is_available() else "cpu"
            dtype: Any = torch.float16 if device == "cuda" else torch.float32
            name: str = LOCAL_MODELS[self.short]
            tokenizer: Any = AutoTokenizer.from_pretrained(name)
            model: Any = AutoModelForCausalLM.from_pretrained(name, dtype=dtype)
            model.to(device)
            model.eval()
            self._tokenizer, self._device = tokenizer, device
            self._model = model  # last: ready() looks at this
            logger.log_info(f"Observers: {name} loaded on {device}.")
        except Exception as error:  # no torch, no model files, no memory...
            self._failed = True
            logger.log_err(f"Observers: the local model could not be loaded: {error}")

    def think(self, system: str, messages: list[Message]) -> str:
        import torch

        with self._lock, torch.no_grad():
            full: list[Message] = [{"role": "system", "content": system}, *messages]
            prompt: str = str(
                self._tokenizer.apply_chat_template(
                    full, tokenize=False, add_generation_prompt=True, enable_thinking=False
                )
            )
            encoded: Any = self._tokenizer(
                prompt, return_tensors="pt", add_special_tokens=False
            ).to(self._device)
            output: Any = self._model.generate(
                **encoded,
                max_new_tokens=LOCAL_MAX_NEW_TOKENS,
                do_sample=True,
                temperature=0.8,
                top_p=0.9,
                top_k=20,
                pad_token_id=self._tokenizer.pad_token_id,
            )
            new_tokens: Any = output[0, encoded["input_ids"].shape[1] :]
            text: str = str(self._tokenizer.decode(new_tokens, skip_special_tokens=True))
        return text.split("</think>")[-1].strip()


class ClaudeMind:
    """The Claude API."""

    def __init__(self, model: str) -> None:
        self.model: str = model or DEFAULT_CLAUDE
        self.label: str = f"Claude, over the internet ({self.model})"
        self._lock: threading.Lock = threading.Lock()
        self._client: Any = None
        self._failed: bool = False

    def ready(self) -> bool:
        return not self._failed and not self._lock.locked()

    def think(self, system: str, messages: list[Message]) -> str:
        import anthropic

        with self._lock:
            if self._client is None:
                try:
                    self._client = anthropic.Anthropic(timeout=CLAUDE_TIMEOUT)
                except anthropic.AnthropicError:  # no credentials at all
                    self._failed = True
                    raise
            response: Any = self._client.beta.messages.create(
                model=self.model,
                max_tokens=CLAUDE_MAX_TOKENS,
                betas=[FALLBACK_BETA],
                fallbacks="default",
                thinking={"type": "adaptive"},
                output_config={"effort": "low"},
                system=system,
                messages=messages,
            )
        if response.stop_reason == "refusal":
            return ""
        return "\n".join(block.text for block in response.content if block.type == "text")


@dataclass(frozen=True)
class MindChoice:
    """A mind setting split up: `local:1.7b` is kind `local`, detail `1.7b`."""

    kind: str
    detail: str


def parse_choice(text: str) -> MindChoice:
    kind, _, detail = text.strip().lower().partition(":")
    if kind not in ("scripted", "local", "claude"):
        kind, detail = "scripted", ""
    return MindChoice(kind, detail.strip())


def default_choice() -> MindChoice:
    """The game's setting, OBSERVER_MIND in server/conf/settings.py (local if unset)."""
    return parse_choice(str(getattr(settings, "OBSERVER_MIND", "local")))


# The minds made so far, one per setting, shared by all observers and players.
_minds: dict[MindChoice, Mind] = {}


def get_mind(persona_mind: str) -> Mind | None:
    """The mind for a persona's `mind:` field, or None for ready-made lines only."""
    choice: MindChoice = (
        default_choice() if persona_mind == "default" else parse_choice(persona_mind)
    )
    if persona_mind != "default" and not choice.detail:
        default: MindChoice = default_choice()
        if default.kind == choice.kind:  # `mind: local` uses the size the game set
            choice = default
    if choice.kind == "scripted":
        return None
    mind: Mind | None = _minds.get(choice)
    if mind is None:
        mind = LocalMind(choice.detail) if choice.kind == "local" else ClaudeMind(choice.detail)
        _minds[choice] = mind
    return mind


def describe(persona_mind: str) -> str:
    """Who thinks up this persona's lines, in words for players."""
    mind: Mind | None = get_mind(persona_mind)
    return "nobody: it reads its ready-made lines" if mind is None else mind.label


def think_later(
    mind: Mind,
    system: str,
    messages: list[Message],
    done: Callable[[str | None], None],
) -> None:
    """
    Think in a worker thread; `done` is then called in the game's own thread with the
    reply, or with None if thinking failed.
    """
    from twisted.internet.threads import deferToThread

    def failed(failure: Any) -> None:
        logger.log_err(f"Observers: thinking failed: {failure.getErrorMessage()}")
        done(None)

    deferred: Any = deferToThread(mind.think, system, messages)
    deferred.addCallbacks(done, failed)
