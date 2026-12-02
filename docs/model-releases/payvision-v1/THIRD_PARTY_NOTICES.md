# Third-Party Notices

## SmolVLM-500M-Instruct

- Publisher: HuggingFaceTB
- Repository: https://huggingface.co/HuggingFaceTB/SmolVLM-500M-Instruct
- Revision: `753c1752602b5e739af7a7fa6947a635051897a3`
- Licence: Apache License, Version 2.0

PayVision uses the original foundation model with a separately trained Low-Rank Adaptation (LoRA) adapter for receipt total extraction.

The original foundation model weights are not merged with the adapter or modified in the packaged release.

The upstream model card and Apache 2.0 licence text are preserved in the accompanying `licences/` directory.

## CORD-v2

- Publisher: naver-clova-ix
- Repository: https://huggingface.co/datasets/naver-clova-ix/cord-v2
- Revision: `7f0115a4b758a71d6473b8d085751692da2fef98`
- Licence: Creative Commons Attribution 4.0 International
- Licence URL: https://creativecommons.org/licenses/by/4.0/

CORD-v2 was used for supervised fine-tuning and evaluation of receipt total extraction.

PayVision acknowledges the original dataset creators and contributors. The dataset was processed to extract and normalize receipt total annotations.

Original dataset images and dataset files are not included in the model deployment bundle.

Additional original dataset attribution requirements will be reviewed before public distribution.

## PayVision LoRA Adapter

The PayVision adapter was trained specifically for receipt total extraction using the pinned SmolVLM foundation model and CORD-v2 training dataset.

The adapter's release licence and the application source code licence will be finalized before public distribution.

## Intended Use

PayVision is an AI engineering portfolio and research demonstration.

Model predictions are unverified candidates and must not be treated as financial authorizations, settlement instructions or autonomous payment decisions.

PayVision does not claim PCI DSS certification, regulatory approval or suitability for unattended high-stakes financial decision-making.

The upstream model and dataset creators do not endorse this project.
