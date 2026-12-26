"""voice-notify — short spoken status notifications for OpenCode.

CLI entry point used by the voice-notify skill (see SKILL.md):

    <python-path> speak.py --lang <fr|en> --text "<short 1-sentence status>"

Pipeline:
    1. Load config.json, merged over DEFAULT_CONFIG below.
    2. Resolve the voice for the requested language; if the Piper model is
       not cached in models/, download it from Hugging Face (unless
       auto_download is disabled).
    3. Synthesize the text to an in-memory WAV with Piper TTS.
    4. Play it: winsound (Windows) or paplay/aplay/ffplay/mpv (Linux).

Notes:
    - Only dependency is piper-tts (see requirements.txt); everything else
      is stdlib.
    - Playback blocks until the speech has finished (by design).
    - On success prints one confirmation line to stdout.
    - All failures print a single "Error: ... Fix: ..." line to stderr and
      exit non-zero, so the caller (an LLM agent) can self-correct.
    - Both the modern `piper_tts` package and the legacy `piper` package are
      supported.
"""

import argparse
import io, copy
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import wave
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
DEFAULT_HF_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main"


# Built-in fallback config; config.json is merged on top of this.
DEFAULT_CONFIG: dict = {
    "default_lang": "en",
    "models_dir": "models",
    "auto_download": True,
    "speed": 1.0,
    "voices": {
        "en": {
            "model": "en_US-amy-low.onnx",
            "speaker": 0,
        }
    },
}


def warn(message: str) -> None:
    """Emit an explicit warning line for the caller (stderr)."""
    print(f"Warning: {message}", file=sys.stderr)


def fail(message: str) -> None:
    """Exit with a single explicit 'Error: ... Fix: ...' line (stderr, exit 1)."""
    sys.exit(f"Error: {message}")


def load_config() -> dict:
    """Load config.json merged over DEFAULT_CONFIG, falling back to defaults on any error."""
    config = copy.deepcopy(DEFAULT_CONFIG)

    if not CONFIG_PATH.exists():
        warn(f"{CONFIG_PATH} not found. Fix: none required, using built-in defaults.")
        return config

    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        warn(f"{CONFIG_PATH} is invalid JSON ({exc}). Fix: repair the file, using built-in defaults for now.")
        return config

    if not isinstance(raw, dict):
        warn(f"{CONFIG_PATH} must contain a JSON object. Fix: wrap settings in {{...}}, using built-in defaults for now.")
        return config

    for key in ("default_lang", "models_dir", "auto_download", "speed", "hf_base_url"):
        if key in raw:
            config[key] = raw[key]

    if isinstance(raw.get("voices"), dict):
        merged_voices = dict(DEFAULT_CONFIG["voices"])
        for lang, voice_cfg in raw["voices"].items():
            if isinstance(voice_cfg, dict) and voice_cfg.get("model"):
                merged_voices[str(lang).lower()] = voice_cfg
        config["voices"] = merged_voices

    return config


def piper_voice_urls(model_name: str, base_url: str) -> tuple[str, str]:
    """Build the Hugging Face (model, config-json) URLs for a Piper voice name.

    Expected name format: <lang>_<REGION>-<dataset>-<quality>.onnx
    (e.g. fr_FR-upmc-medium.onnx), mirrored by the rhasspy/piper-voices repo layout.
    """
    stem = model_name[:-5] if model_name.endswith(".onnx") else model_name
    locale, rest = stem.split("-", 1)
    dataset, quality = rest.rsplit("-", 1)
    lang_code = locale.split("_", 1)[0]

    prefix = f"{base_url.rstrip('/')}/{lang_code}/{locale}/{dataset}/{quality}/{stem}.onnx"
    return prefix, f"{prefix}.json"


def download_file(url: str, dest: Path) -> None:
    """Download url to dest atomically (write to .part, then rename)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part_path = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "opencode-voice-notify/1.0"})

    try:
        with urllib.request.urlopen(req, timeout=60) as resp, part_path.open("wb") as out:
            shutil.copyfileobj(resp, out)
        os.replace(part_path, dest)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if part_path.exists():
            part_path.unlink(missing_ok=True)
        raise RuntimeError(f"Download failed from {url}: {exc}") from exc


def ensure_model_files(voice_cfg: dict, models_dir: Path, auto_download: bool, base_url: str) -> Path:
    """Return the local model path, downloading model + sidecar .json if missing."""
    model_name = voice_cfg.get("model")
    if not model_name:
        fail("voice configuration has no 'model' key. Fix: add \"model\": \"<lang>_<REGION>-<dataset>-<quality>.onnx\" to the voice entry in config.json.")

    model_path = models_dir / model_name
    json_path = Path(f"{model_path}.json")

    missing_model = not model_path.exists()
    missing_json = not json_path.exists()

    if not missing_model and not missing_json:
        return model_path

    if not auto_download:
        missing = [str(p) for p, is_miss in ((model_path, missing_model), (json_path, missing_json)) if is_miss]
        fail(f"model file(s) missing: {', '.join(missing)}. Fix: set \"auto_download\": true in config.json, or download them manually into {models_dir}.")

    try:
        model_url, json_url = piper_voice_urls(model_name, base_url)
    except ValueError:
        fail(f"unrecognized Piper model name '{model_name}'. Fix: use the format <lang>_<REGION>-<dataset>-<quality>.onnx (e.g. en_US-amy-low.onnx).")

    try:
        if missing_model:
            warn(f"downloading {model_name} on first use (one-time, may take a minute).")
            download_file(model_url, model_path)
        if missing_json:
            download_file(json_url, json_path)
    except RuntimeError as exc:
        fail(f"{exc} Fix: check network access to huggingface.co, or set 'hf_base_url' in config.json / pre-place files in {models_dir}.")

    return model_path


def resolve_voice(config: dict, lang: str | None) -> tuple[str, Path, int]:
    """Pick the voice for `lang` (falling back to default_lang); returns (lang, model path, speaker)."""
    voices = config.get("voices", {})
    default_lang = config.get("default_lang")
    chosen_lang = (lang or default_lang or "").lower()

    if chosen_lang not in voices:
        if default_lang and default_lang in voices:
            warn(f"language '{chosen_lang}' not configured. Falling back to default '{default_lang}'.")
            chosen_lang = default_lang
        else:
            fail(
                f"language '{chosen_lang}' not configured. "
                f"Available languages: {', '.join(sorted(voices))}. "
                f"Fix: pass --lang with one of these, or add a \"voices.{chosen_lang}\" entry to config.json."
            )

    voice_cfg = voices[chosen_lang]
    models_dir = Path(config.get("models_dir", "models"))
    if not models_dir.is_absolute():
        models_dir = BASE_DIR / models_dir

    auto_download = bool(config.get("auto_download", True))
    base_url = str(config.get("hf_base_url", DEFAULT_HF_BASE))
    model_path = ensure_model_files(voice_cfg, models_dir, auto_download, base_url)
    speaker = int(voice_cfg.get("speaker", 0))
    return chosen_lang, model_path, speaker


def load_piper():
    """Import Piper (modern piper_tts package, or legacy piper) with an actionable error."""
    try:
        from piper_tts import PiperVoice, SynthesisConfig  # type: ignore[import-not-found]
        return PiperVoice, SynthesisConfig
    except ImportError:
        pass

    try:
        from piper.voice import PiperVoice  # type: ignore[no-redef]
        return PiperVoice, None
    except ImportError:
        fail(
            f"piper-tts is not installed for this Python interpreter ({sys.executable}). "
            f"Fix: run 'pip install piper-tts' using this interpreter, or invoke speak.py "
            f"with a Python that has piper-tts installed."
        )


def synthesize_to_bytes(model_path: Path, text: str, speaker: int, speed: float) -> bytes:
    """Synthesize `text` with Piper and return the WAV file content as bytes.

    `speed` > 1 shortens speech (mapped to Piper's length_scale = 1/speed).
    """
    length_scale = 1.0 / speed if speed > 0 else 1.0
    buffer = io.BytesIO()

    PiperVoice, SynthesisConfig = load_piper()

    try:
        voice = PiperVoice.load(str(model_path))
    except Exception as exc:
        fail(f"failed to load model {model_path.name} ({exc}). Fix: delete the file to force a re-download, or check the 'model' entry in config.json.")

    # Only pass a speaker id for multi-speaker models.
    speaker_id = speaker if getattr(voice.config, "num_speakers", 1) > 1 else None

    if SynthesisConfig is not None and hasattr(voice, "synthesize_wav"):
        syn_config = SynthesisConfig(
            speaker_id=speaker_id,
            length_scale=length_scale,
        )
        with wave.open(buffer, "wb") as wav_file:
            voice.synthesize_wav(text, wav_file, syn_config=syn_config)
        return buffer.getvalue()

    # Fallback for the legacy piper API (pre-SynthesisConfig).
    with wave.open(buffer, "wb") as wav_file:
        voice.synthesize(text, wav_file, speaker_id=speaker_id, length_scale=length_scale)
    return buffer.getvalue()


def play_audio_bytes(wav_bytes: bytes) -> None:
    """Play WAV bytes on the current platform; blocks until playback ends (by design)."""
    system = platform.system()

    if system == "Windows":
        import winsound
        winsound.PlaySound(wav_bytes, winsound.SND_MEMORY)
        return

    players = [
        (["paplay"], []),
        (["aplay"], ["-q", "-"]),
        (["ffplay"], ["-nodisp", "-autoexit", "-loglevel", "quiet", "-i", "pipe:0"]),
        (["mpv"], ["--no-video", "--really-quiet", "-"]),
    ]
    for cmd, args in players:
        if shutil.which(cmd[0]):
            subprocess.run([*cmd, *args], input=wav_bytes, check=False)
            return

    fail("no audio player found on this system. Fix: install one of paplay, aplay, ffplay or mpv.")


def fix_mojibake(text: str) -> str:
    """Repair text whose UTF-8 bytes were misread as Windows-1252 by the shell.

    Typical corruption: 'Tâche terminée.' arrives as 'TÃ¢che terminÃ©e.' when a
    shell/codepage layer breaks the argument encoding. Detected and reversed
    transparently so the caller never has to care about console code pages.
    """
    if any(marker in text for marker in ("Ã", "Â", "â€")):  # tell-tale of UTF-8 read as cp1252
        try:
            repaired = text.encode("cp1252").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return text
        warn("shell mangled the text encoding (console codepage issue); auto-corrected before speaking.")
        return repaired
    return text


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Speak one short status sentence out loud (voice-notify skill).",
        epilog="Blocking by design: the command waits until the sentence has been spoken. "
               "Success prints 'Spoke [lang]: <text>'.",
    )
    parser.add_argument("--lang", "-l", default=None,
                        help="Language code (e.g. fr, en). Optional: defaults to 'default_lang' from config.json.")
    # nargs="+" tolerates unquoted multi-word text (--text Task finished) and joins it back.
    parser.add_argument("--text", "-t", required=True, nargs="+",
                        help="One short sentence to speak (max ~10 words).")
    args = parser.parse_args()

    text = fix_mojibake(" ".join(args.text).strip())
    if not text:
        print("Skipped: --text was empty, nothing spoken.")
        return

    config = load_config()
    chosen_lang, model_path, speaker = resolve_voice(config, args.lang)
    speed = float(config.get("speed", 1.0))

    wav_bytes = synthesize_to_bytes(model_path, text, speaker, speed)
    play_audio_bytes(wav_bytes)

    print(f"Spoke [{chosen_lang}]: {text}")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # single readable line for the caller instead of a traceback
        sys.exit(f"Error: unexpected failure: {exc!r}. Fix: verify config.json and the files in models/, then retry once; if it persists, report this message verbatim.")
