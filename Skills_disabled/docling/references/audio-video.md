# Audio and video transcription

Audio (WAV, MP3 and others) and video (MP4, MOV, MKV, WebM, AVI) go through automatic speech recognition (ASR) into a timestamped transcript. Video also gets representative keyframes.

## CLI

```bash
docling interview.wav --to md --output "${TMPDIR:-/tmp}"                            # whisper_tiny
docling interview.wav --asr-model whisper_turbo
docling meeting.mp4 --asr-model granite_speech_4_1_2b_plus                  # phrase times and speaker labels
docling lecture.mp4 --video-sampling-mode scene --video-cuts-per-minute 2
```

- `docling models --asr` lists the presets, the backend this machine selects for each, and which give real times (`Times`) and speaker labels (`Spk`).
- `--asr-language en` applies only to Transformers and mlx-audio backends; native Whisper ignores it.
- A suffix forces a backend: `_native`, `_mlx_whisper`, `_mlx_audio`, `_transformers`, `_s2t`. A forced backend that cannot run is an error.
- `granite_speech_4_1_2b_plus` costs one decoding pass each for times and speakers; `--no-asr-timestamps` or `--no-asr-speakers` drops one.
- Video frames: `--video-sampling-mode fixed` (every `--video-frame-interval` seconds, default 10) or `scene` (`--video-prominence`, `--video-cuts-per-minute`). `--video-diarization` labels speakers for any model and needs `resemblyzer`.
- Media played by PPTX or ODP slides: `--convert-media` transcribes it into the slide's track. `--keep-media` keeps the file so `--to dclx` stores it.

## Install

- Whisper: `docling[audio]` (`docling-slim[format-audio]`); video adds `docling-slim[format-video]`, which needs a C compiler.
- Granite Speech, Parakeet and Nemotron: `docling[asr]` (`docling-slim[models-asr-inline]`), or one engine with `feat-asr-transformers` or `feat-asr-mlx-audio` (Apple Silicon, no torch).
- Offline: `docling-tools models download whisper_tiny --output-dir /models`, then `--asr-model whisper_tiny_native --artifacts-path /models`. `--all` skips ASR models unless you add `--asr`.

## Python

```python
from docling.datamodel import asr_model_specs
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import AsrPipelineOptions
from docling.document_converter import AudioFormatOption, DocumentConverter
from docling.pipeline.asr_pipeline import AsrPipeline

opts = AsrPipelineOptions(asr_options=asr_model_specs.WHISPER_TURBO)
converter = DocumentConverter(format_options={
    InputFormat.AUDIO: AudioFormatOption(pipeline_cls=AsrPipeline, pipeline_options=opts),
})
print(converter.convert("interview.wav").document.export_to_markdown())
```

- `asr_model_specs` holds one constant per preset (`GRANITE_SPEECH_5_0_2B`, `WHISPER_TINY_TRANSFORMERS`, ...). Copy a preset with `.model_copy(deep=True)` before changing it. Native Whisper presets such as `WHISPER_TURBO` take `language`; Transformers and mlx-audio presets also take `prompt` and `revision`.
- Video uses `VideoPipeline` with `VideoPipelineOptions`. `max_sampled_frames` defaults to 200. With `document_timeout` set, running out of time gives `PARTIAL_SUCCESS` with a timeout error.
