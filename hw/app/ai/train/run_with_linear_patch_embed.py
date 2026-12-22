# Wrapper used on the rental: Conv3d in Qwen3-VL patch_embed is pathologically slow with torch 2.9 + cu128
# (kernel == stride, so it is mathematically a Linear layer on the flattened patch). Same math, fast kernel.
import os, runpy, sys
import torch
import torch.nn.functional as F
from transformers.models.qwen3_vl import modeling_qwen3_vl as m

def _fwd(self, hidden_states):
    w = self.proj.weight
    x = hidden_states.view(-1, self.in_channels * self.temporal_patch_size * self.patch_size * self.patch_size).to(w.dtype)
    return F.linear(x, w.view(self.embed_dim, -1), self.proj.bias)

if os.environ.get("HW_LINEAR_PATCH_EMBED", "1") == "1":
    m.Qwen3VLVisionPatchEmbed.forward = _fwd
sys.argv = ['ai/train/train_lora.py'] + sys.argv[1:]
runpy.run_path('ai/train/train_lora.py', run_name='__main__')
