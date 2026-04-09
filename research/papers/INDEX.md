# Papers Index

> PDFs may be committed or gitignored depending on size/licensing. This index is the source of truth for what we've cited and where to find it.

## Core prior art

| Key | Citation | Link | Local PDF | Relevance to TinyMem |
|:---|:---|:---|:---|:---|
| park2023 | Park, J. S. et al. (2023). *Generative Agents: Interactive Simulacra of Human Behavior.* | [arXiv:2304.03442](https://arxiv.org/abs/2304.03442) | — | Recency × importance × relevance scoring; reflection-based consolidation. Closest precedent. |
| sumers2023 | Sumers, T. R. et al. (2023). *Cognitive Architectures for Language Agents (CoALA).* | [arXiv:2309.02427](https://arxiv.org/abs/2309.02427) | — | Theoretical framework TinyMem implicitly implements. Identifies gaps our anchor+chain fills. |
| packer2023 | Packer, C. et al. (2023). *MemGPT: Towards LLMs as Operating Systems.* | [arXiv:2310.08560](https://arxiv.org/abs/2310.08560) | — | OS-style memory tiering; alternative architectural model. |
| collins1975 | Collins, A. M. & Loftus, E. F. (1975). *A Spreading-Activation Theory of Semantic Processing.* Psychological Review, 82(6), 407–428. | [DOI:10.1037/0033-295X.82.6.407](https://doi.org/10.1037/0033-295X.82.6.407) | — | Cognitive-science foundation for memory chains. |

## Supporting / adjacent

| Key | Citation | Link | Local PDF | Relevance |
|:---|:---|:---|:---|:---|
| _(add as encountered)_ | | | | |

## How to add a paper

1. Append a row to the appropriate table above.
2. Add a reading note at `research/notes/<key>-<slug>.md` summarizing the paper and extracting claims relevant to TinyMem.
3. If the PDF is freely distributable and < ~5 MB, commit it under `research/papers/<key>-<slug>.pdf` and update the `.gitignore` exception.
