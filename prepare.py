from pathlib import Path
from urllib.request import urlopen
from hashlib import sha256

models = {'d.onnx':'face_detection_yunet/face_detection_yunet_2023mar.onnx',
          'r.onnx':'face_recognition_sface/face_recognition_sface_2021dec.onnx'}
for line in Path('checksums.txt').read_text().splitlines():
    digest, filename = line.split()
    dest = Path(filename)
    if dest.name not in models:
        continue
    if not dest.exists():
        url = 'https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/' + models[dest.name]
        with urlopen(url, timeout=120) as response:
            data = response.read()
        if sha256(data).hexdigest() != digest:
            raise ValueError(filename)
        dest.write_bytes(data)
    if sha256(dest.read_bytes()).hexdigest() != digest:
        raise ValueError(filename)
