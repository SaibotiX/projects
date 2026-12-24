"""Turns the published files of Pythia into the plain files the page reads.

A checkpoint is a zip archive with one block of half-precision numbers per matrix and a pickle that
names them. The pickle is read with everything forbidden except those names, so a tampered file
cannot run code. The result is every number in the order of the struct in engine/neox.c.
"""
import collections, io, pickle, zipfile

LAYER = ["input_layernorm.weight", "input_layernorm.bias",
         "post_attention_layernorm.weight", "post_attention_layernorm.bias",
         "attention.query_key_value.weight", "attention.query_key_value.bias",
         "attention.dense.weight", "attention.dense.bias",
         "mlp.dense_h_to_4h.weight", "mlp.dense_h_to_4h.bias",
         "mlp.dense_4h_to_h.weight", "mlp.dense_4h_to_h.bias"]
ORDER = (["gpt_neox.embed_in.weight"]
         + [f"gpt_neox.layers.{n}.{part}" for n in range(12) for part in LAYER]
         + ["gpt_neox.final_layer_norm.weight", "gpt_neox.final_layer_norm.bias", "embed_out.weight"])
NUMBERS = 162_322_944


class Names(pickle.Unpickler):
    def persistent_load(self, key):
        return key[2]                                   # ("storage", type, name, place, length)

    def find_class(self, module, name):
        if name == "_rebuild_tensor_v2":
            return lambda storage, offset, size, stride, *rest: (storage, offset, size)
        if name == "OrderedDict":
            return collections.OrderedDict
        if module == "torch" and name.endswith("Storage"):
            return name
        raise pickle.UnpicklingError(f"this file asks for {module}.{name}, which no model needs")


def unpack(source, target):
    with zipfile.ZipFile(source) as archive:
        top = archive.namelist()[0].split("/")[0]
        table = Names(io.BytesIO(archive.read(f"{top}/data.pkl"))).load()
        written = 0
        with open(target, "wb") as out:
            for name in ORDER:
                storage, offset, size = table[name]
                count = 1
                for n in size:
                    count *= n
                block = archive.read(f"{top}/data/{storage}")
                piece = block[offset * 2:(offset + count) * 2]
                if len(piece) != count * 2:
                    raise ValueError(f"{name} is not stored in half precision")
                out.write(piece)
                written += count
    if written != NUMBERS:
        raise ValueError(f"{written} numbers instead of {NUMBERS}")
