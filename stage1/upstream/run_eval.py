import torch


def prompt_string(tok, built):
    """the chat-templated prompt. Tool results ("ipython" messages) are written as raw text: the Llama-3.1 template would
    JSON-quote a string tool result, while Meta's reference format, and David's seplib/chatfmt.render, write it as is."""
    if built["kind"] == "raw":
        return built["text"]
    raw, msgs = [], []
    for i, m in enumerate(built["messages"]):
        if m["role"] == "ipython":
            msgs.append({"role": "user", "content": f"@@IPY{i}@@"}); raw.append((i, m["content"]))
        else:
            msgs.append(m)
    chat = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    for i, c in raw:
        hdr = f"<|start_header_id|>user<|end_header_id|>\n\n@@IPY{i}@@"
        assert chat.count(hdr) == 1, "the tool layout expects the Llama-3 chat header format"
        chat = chat.replace(hdr, f"<|start_header_id|>ipython<|end_header_id|>\n\n{c.strip()}")
    return chat


def doc_spans(prompt, texts):
    """character span of each document text in the prompt, found left to right"""
    spans, pos = [], 0
    for t in texts:
        a = prompt.find(t, pos)
        if a < 0:
            raise RuntimeError("document text not found in the rendered prompt")
        spans.append((a, a + len(t))); pos = a + len(t)
    return spans


def token_values(offsets, spans, values):
    """per-token value: the value of the document whose characters the token overlaps, else 0"""
    out = torch.zeros(len(offsets))
    for j, (o0, o1) in enumerate(offsets):
        if o1 <= o0:
            continue
        for (a, b), v in zip(spans, values):
            if o1 > a and o0 < b:
                out[j] = v; break
    return out
