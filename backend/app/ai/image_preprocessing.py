"""Versioned image preprocessing shared by training and inference."""
from torchvision import transforms
from torchvision.models import ResNet18_Weights


def image_transform(mode='center_crop'):
    if mode == 'center_crop':
        return ResNet18_Weights.DEFAULT.transforms()
    if mode == 'full_frame':
        # Screenshots often put the logo and login form in opposite columns.
        # Preserve both rather than dropping the sides with a square crop.
        return transforms.Compose([
            transforms.Resize((224, 224), antialias=True),
            transforms.ToTensor(),
            transforms.Normalize(mean=(.485, .456, .406), std=(.229, .224, .225)),
        ])
    raise ValueError(f'Unknown image preprocessing mode: {mode}')
