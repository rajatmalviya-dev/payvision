import torch
from torch import nn


def demonstrate_autograd() -> None:
    """Demonstrate automatic differentiation on the GPU."""
    x = torch.tensor(
        3.0,
        device="cuda",
        requires_grad=True,
    )

    y = x**2 + 2 * x
    y.backward()

    print("\n--- Automatic differentiation ---")
    print("Input:", x.item())
    print("Output:", y.item())
    print("Gradient:", x.grad)

    assert x.grad is not None
    assert x.grad.item() == 8.0


def train_model() -> None:
    """Train a toy model to predict receipt totals."""
    torch.manual_seed(42)

    device = torch.device("cuda")
    torch.cuda.reset_peak_memory_stats()

    # Synthetic normalized receipt line-item amounts.
    features = torch.rand(1024, 3, device=device)

    # The target is the sum of the three line items.
    targets = features.sum(dim=1, keepdim=True)

    # Three input features and one output.
    model = nn.Linear(3, 1).to(device)

    loss_fn = nn.MSELoss()

    optimizer = torch.optim.Adam(
        model.parameters(),
        lr=0.05,
    )

    print("\n--- Model training ---")

    model.train()

    for epoch in range(200):
        optimizer.zero_grad(set_to_none=True)

        predictions = model(features)
        loss = loss_fn(predictions, targets)

        loss.backward()
        optimizer.step()

        if epoch % 20 == 0 or epoch == 199:
            print(f"Epoch {epoch:03d} | Loss: {loss.item():.8f}")

    print("\n--- Learned parameters ---")
    print("Weights:", model.weight.detach())
    print("Bias:", model.bias.detach())

    model.eval()

    sample = torch.tensor(
        [[0.2, 0.3, 0.4]],
        device=device,
    )

    with torch.inference_mode():
        prediction = model(sample)

        with torch.autocast(
            device_type="cuda",
            dtype=torch.bfloat16,
        ):
            bf16_prediction = model(sample)

    print("\n--- Inference ---")
    print("Expected total: 0.9")
    print("FP32 prediction:", prediction.item())
    print("BF16 prediction:", bf16_prediction.item())

    torch.testing.assert_close(
        prediction,
        torch.tensor([[0.9]], device=device),
        atol=0.03,
        rtol=0,
    )

    torch.cuda.synchronize()

    peak_memory = torch.cuda.max_memory_allocated()

    print("\n--- GPU memory ---")
    print(f"Peak allocated: {peak_memory / 1024**2:.2f} MiB")
    print("Training and inference: PASSED")


def main() -> None:
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable")

    print("GPU:", torch.cuda.get_device_name(0))

    demonstrate_autograd()
    train_model()


if __name__ == "__main__":
    main()
