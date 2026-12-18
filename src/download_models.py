"""Tai model OmniVoice + Whisper thanh file thuong (khong dung symlink -> chay tot tren Windows)."""
import os
import shutil
import sys

from huggingface_hub import snapshot_download

app_dir = sys.argv[1]
models = os.path.join(app_dir, "models")
omni = os.path.join(models, "OmniVoice")
whisper = os.path.join(models, "whisper-large-v3-turbo")

# Da toi uu float16 (BAMBOO Voice tu lam khi khoi dong) -> khong tai lai ban float32 2,4 GB
if os.path.isfile(os.path.join(omni, ".bamboo_fp16")) and os.path.isfile(os.path.join(omni, "model.safetensors")):
    print("Model OmniVoice da co (ban gon float16) - bo qua tai lai", flush=True)
else:
    print("Tai k2-fsa/OmniVoice ...", flush=True)
    snapshot_download("k2-fsa/OmniVoice", local_dir=omni)

tok = os.path.join(omni, "audio_tokenizer")
if not os.path.isdir(tok):
    print("Tai bosonai/higgs-audio-v2-tokenizer ...", flush=True)
    snapshot_download("bosonai/higgs-audio-v2-tokenizer", local_dir=tok)

print("Tai openai/whisper-large-v3-turbo ...", flush=True)
snapshot_download("openai/whisper-large-v3-turbo", local_dir=whisper)

# Xoa cache cu (ban tai loi do symlink) de giai phong dung luong
shutil.rmtree(os.path.join(models, "hub"), ignore_errors=True)

with open(os.path.join(app_dir, "models.ok"), "w") as f:
    f.write("ok\n")
print("Models OK", flush=True)
