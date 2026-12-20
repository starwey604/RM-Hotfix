"""Local BGE encoder and content-addressed manual embeddings. No network at query time."""

import hashlib
import io
import json
from pathlib import Path
from urllib.request import urlopen

from .fetch_qa import atomic_write

ROOT = Path(__file__).resolve().parents[1] / ".cache/embeddings/bge-small-zh-v1.5"
REV = "75c43b069aac4d136ba6bc1122f995fedcfd2781"
FILES = {
    "onnx/model.onnx": "69a0b846f4f116b5e6aabf9546ea6754d02264f3211a13a1bd69b31b8040749a",
    "tokenizer.json": "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26",
}


def model_files(directory, download=False):
    for name, checksum in FILES.items():
        path = directory / Path(name).name
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == checksum:
            continue
        if not download:
            raise ValueError(
                "本地模型缺失或校验失败，先运行 python -m rm_hotfix.embeddings"
            )
        url = f"https://huggingface.co/Xenova/bge-small-zh-v1.5/resolve/{REV}/{name}"
        with urlopen(url, timeout=120) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != checksum:
            raise ValueError(f"模型文件校验失败 {name}")
        directory.mkdir(parents=True, exist_ok=True)
        atomic_write(path, data)


class VectorIndex:
    """Rows are text windows. Return the maximum cosine similarity per original block."""

    def __init__(self, passages, directory=ROOT):
        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise ValueError("请先安装 requirements-vectors.txt 中的可选依赖") from exc
        model_files(directory)
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512)
        config = ort.SessionOptions()
        config.intra_op_num_threads = 3
        self.session = ort.InferenceSession(
            str(directory / "model.onnx"), config, providers=["CPUExecutionProvider"]
        )
        self.keys = [k for k, _ in passages]
        digest = hashlib.sha256(
            json.dumps([REV, "cls-v1", passages], ensure_ascii=False).encode()
        ).hexdigest()
        self.path = directory / f"{digest}.npz"
        self.cached = self.path.exists()
        if self.cached:
            with np.load(self.path, allow_pickle=False) as cache:
                self.matrix = cache["matrix"]
                self.tokens = int(cache["tokens"])
        else:
            self.matrix, self.tokens = self.encode([text for _, text in passages])
            buf = io.BytesIO()
            np.savez(buf, matrix=self.matrix, tokens=self.tokens)
            atomic_write(self.path, buf.getvalue())
        if (
            self.matrix.shape != (len(passages), 512)
            or not np.isfinite(self.matrix).all()
        ):
            raise ValueError("本地向量索引无效，请移除 " + str(self.path))

    def encode(self, texts):
        import numpy as np

        ids = [self.tokenizer.encode(t).ids for t in texts]
        order = sorted(range(len(ids)), key=lambda i: len(ids[i]))
        matrix = np.empty((len(ids), 512), dtype=np.float32)
        for offset in range(0, len(order), 16):
            ix = order[offset : offset + 16]
            batch = np.zeros((len(ix), len(ids[ix[-1]])), dtype=np.int64)
            mask = np.zeros_like(batch)
            for j, i in enumerate(ix):
                batch[j, : len(ids[i])] = ids[i]
                mask[j, : len(ids[i])] = 1
            vectors = self.session.run(
                ["last_hidden_state"],
                {
                    "input_ids": batch,
                    "attention_mask": mask,
                    "token_type_ids": np.zeros_like(batch),
                },
            )[0][:, 0, :]
            matrix[ix] = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
        return matrix, sum(map(len, ids))

    def search(self, query):
        import numpy as np

        vectors, tokens = self.encode(
            ["为这个句子生成表示以用于检索相关文章：" + query]
        )
        scores = np.einsum("ij,j->i", self.matrix, vectors[0])
        best = {}
        for key, value in zip(self.keys, scores, strict=True):
            best[key] = max(best.get(key, -1), float(value))
        return best, tokens


if __name__ == "__main__":
    model_files(ROOT, download=True)
    print("已校验本地模型", ROOT)
