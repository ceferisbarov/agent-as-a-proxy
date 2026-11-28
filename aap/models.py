"""Model loading shared by optimization and local monitoring."""


def load_model(model_id, device="cuda"):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable. Use --device cpu for a small smoke test.")
    model = AutoModelForCausalLM.from_pretrained(
        model_id,
        torch_dtype=torch.float16 if device == "cuda" else torch.float32,
        device_map=device,
    ).eval()
    # Gradients are needed only for the optimized input tokens.
    model.requires_grad_(False)
    return model, AutoTokenizer.from_pretrained(model_id)
