"""Optional offline adapters. Production workflow does not import this module."""

import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

from knowledge_classifier import normalize
from knowledge_semantic import InputTooLong


STATIC_WHEEL_SHA256 = "5e6329fe3fecedb1d1a02c3ea2172ee0fede6cea6e4aefb6a02d832dba78a310"
STATIC_VOCAB = "en_core_web_md/en_core_web_md-3.8.0/vocab/"
ONNX_PROFILES = {
    "sentence-transformers/all-MiniLM-L6-v2": ("mean", "", "", 256, "Apache-2.0"),
    "BAAI/bge-small-en-v1.5": ("cls", "Represent this sentence for searching relevant passages: ", "", 512, "MIT"),
    "intfloat/e5-small-v2": ("mean", "query: ", "passage: ", 512, "MIT"),
}


def verified_bytes(path, digest, *, max_bytes=256 * 1024 ** 2):
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("SHA-256 pin required.")
    with Path(path).open("rb") as source:
        data = source.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("Model asset exceeds the local size limit.")
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("File did not match its SHA-256 pin.")
    return data


class StaticWordVectors:
    """Mean-pooled public spaCy word vectors. Does not import or install the wheel."""

    def __init__(self, wheel):
        import numpy as np
        import srsly
        from spacy.strings import hash_string

        self.np = np
        self.hash_string = hash_string
        wheel_bytes = verified_bytes(wheel, STATIC_WHEEL_SHA256)
        with ZipFile(BytesIO(wheel_bytes)) as archive:
            self.vectors = np.load(BytesIO(archive.read(STATIC_VOCAB + "vectors")), allow_pickle=False)
            self.rows = srsly.msgpack_loads(archive.read(STATIC_VOCAB + "key2row"))

    def embed(self, texts, *, role):
        vectors = []
        for text in texts:
            rows = [self.rows[self.hash_string(word)] for word in normalize(text).split()
                    if self.hash_string(word) in self.rows]
            vector = self.vectors[rows].mean(axis=0) if rows else self.np.zeros(self.vectors.shape[1])
            vectors.append(vector)
        return vectors


class LocalOnnxEmbedder:
    """Run a verified, single-file ONNX transformer graph on CPU with no downloads."""

    def __init__(self, manifest_path, *, threads=2):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        if not 1 <= threads <= 8:
            raise ValueError("Invalid CPU thread limit.")
        path = Path(manifest_path)
        manifest = json.loads(path.read_text(encoding="utf-8"))
        self.model = manifest["model"]
        self.revision = manifest["revision"]
        if not isinstance(self.revision, str) or not re.fullmatch(r"[a-f0-9]{40}", self.revision):
            raise ValueError("An immutable model revision is required.")
        self.pooling, self.query_prefix, self.profile_prefix, self.max_tokens, license_id = ONNX_PROFILES[self.model]
        if manifest["license"] != license_id:
            raise ValueError("Model license did not match its reviewed family.")
        graph = verified_bytes(path.parent / "model.onnx", manifest["model_sha256"])
        tokenizer = verified_bytes(path.parent / "tokenizer.json", manifest["tokenizer_sha256"],
                                   max_bytes=16 * 1024 ** 2)
        self.tokenizer = Tokenizer.from_str(tokenizer.decode("utf-8"))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        self.pad_id = self.tokenizer.token_to_id("[PAD]")
        if self.pad_id is None:
            raise ValueError("Model tokenizer has no padding token.")
        ort.disable_telemetry_events()
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.log_severity_level = 4
        self.session = ort.InferenceSession(graph, sess_options=options, providers=["CPUExecutionProvider"])
        self.inputs = {item.name for item in self.session.get_inputs()}
        if not {"input_ids", "attention_mask"} <= self.inputs <= {"input_ids", "attention_mask", "token_type_ids"}:
            raise ValueError("Unexpected model inputs.")
        self.output = manifest["output"]
        if self.output not in {item.name for item in self.session.get_outputs()}:
            raise ValueError("Pinned output not present.")
        self.np = np

    def embed(self, texts, *, role):
        np = self.np
        prefix = self.query_prefix if role == "query" else self.profile_prefix
        if not texts:
            return []
        if any(len(text) > 32768 for text in texts):
            raise InputTooLong
        tokens = self.tokenizer.encode_batch([prefix + text for text in texts])
        width = max(len(item.ids) for item in tokens)
        if width > self.max_tokens:
            raise InputTooLong
        ids = np.full((len(tokens), width), self.pad_id, dtype=np.int64)
        mask = np.zeros_like(ids)
        types = np.zeros_like(ids)
        for index, item in enumerate(tokens):
            size = len(item.ids)
            ids[index, :size] = item.ids
            mask[index, :size] = item.attention_mask
            types[index, :size] = item.type_ids
        inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": types}
        hidden = self.session.run([self.output], {name: inputs[name] for name in self.inputs})[0]
        if hidden.ndim != 3 or hidden.shape[:2] != ids.shape:
            raise ValueError("Expected token-level model output.")
        if self.pooling == "cls":
            return hidden[:, 0, :]
        return (hidden * mask[:, :, None]).sum(axis=1) / np.maximum(mask.sum(axis=1, keepdims=True), 1)
