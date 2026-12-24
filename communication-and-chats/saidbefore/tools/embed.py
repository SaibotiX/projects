"""Sentence vectors from the multilingual MiniLM model, shared by the builder and the server."""
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


class Embedder:
    def __init__(self, folder, threads=2):
        self.tok = Tokenizer.from_file(f'{folder}/tokenizer.json')
        self.tok.enable_truncation(56)
        self.tok.enable_padding(pad_id=1, pad_token='<pad>')
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = threads
        self.net = ort.InferenceSession(f'{folder}/model.onnx', opt, providers=['CPUExecutionProvider'])
        self.names = {i.name for i in self.net.get_inputs()}

    def __call__(self, texts, batch=32):
        """One unit-length row of 384 numbers for each text."""
        out = np.zeros((len(texts), 384), np.float32)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        for at in range(0, len(order), batch):
            idx = order[at:at + batch]
            enc = self.tok.encode_batch([texts[i] for i in idx])
            ids = np.array([e.ids for e in enc], np.int64)
            mask = np.array([e.attention_mask for e in enc], np.int64)
            feed = {'input_ids': ids, 'attention_mask': mask, 'token_type_ids': np.zeros_like(ids)}
            hidden = self.net.run(None, {k: v for k, v in feed.items() if k in self.names})[0]
            mean = (hidden * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
            out[idx] = mean / np.linalg.norm(mean, axis=1, keepdims=True)
        return out
