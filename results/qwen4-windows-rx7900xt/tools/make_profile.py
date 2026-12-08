"""Write the uniform 40 x 256 expert profile with the Terminal's own function (qwen4_family.write_uniform_profile), the file the
Qwen4 GGUF setup names expert-profile-40x256.bin. argv[1] = output path."""
import hashlib, sys
from pathlib import Path
from strata_control import qwen4_family as q

out = Path(sys.argv[1])
q.write_uniform_profile(out, 40, 256, backend="hip", archs=["gfx1100"])
b = out.read_bytes()
print(out, len(b), hashlib.sha256(b).hexdigest())
