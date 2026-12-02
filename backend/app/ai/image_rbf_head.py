"""Differentiable binary RBF classifier; keeps Grad-CAM on the actual output."""
import torch


class RBFHead(torch.nn.Module):
    def __init__(self, support_vectors, coefficients, intercept, mean, scale, gamma):
        super().__init__()
        for name, value in (('support_vectors', support_vectors), ('coefficients', coefficients),
                            ('intercept', intercept), ('mean', mean), ('scale', scale), ('gamma', gamma)):
            self.register_buffer(name, torch.as_tensor(value, dtype=torch.float32))

    def forward(self, features):
        features = (features - self.mean) / self.scale
        distances = (features.square().sum(1, keepdim=True)
                     + self.support_vectors.square().sum(1).unsqueeze(0)
                     - 2 * features @ self.support_vectors.T).clamp_min(0)
        decision = torch.exp(-self.gamma * distances) @ self.coefficients + self.intercept
        return torch.stack((-decision / 2, decision / 2), dim=1)


def head_from_state(state):
    return RBFHead(*(state['fc.' + name] for name in (
        'support_vectors', 'coefficients', 'intercept', 'mean', 'scale', 'gamma')))
