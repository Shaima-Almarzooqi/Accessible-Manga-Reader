# How well models read a comic

A reader who cannot see the page cannot tell when a model is wrong. So we measure it: two books, pages
whose every line we wrote down beforehand with the person who says it, and a count of what each model
made of them. All figures below are from 18 December 2026.

## In short

- **Copying the words is solved.** Nearly every model copies the lettering almost perfectly.
- **Knowing who speaks is not.** On a page with four men in suits the best model without help named the
  right person in 70% of the lines, most named about half.
- **A cast list helps more than a better model.** Five lines about who is in the story took Claude
  Haiku 5.5, the cheapest Claude, from 58% to 93%: as good as anything we tried, for about 30 dollar
  cents per hundred pages.
- **Thinking harder is no remedy.** Some models gain, some lose, and some think until nothing is left to
  answer with. The best setting differs per model.
- **An easy page proves nothing.** GLM-5.3-Flash was among the best on the easy book and the worst on the
  hard one.

## Which models we used

These exact models, and no others. Claude directly from Anthropic, the rest from Together.

| Name here | Model | Service |
| --- | --- | --- |
| Haiku 5.5 | `claude-haiku-5-5` | Anthropic |
| Sonnet 5.5 | `claude-sonnet-5-5` | Anthropic |
| DeepSeek V4.1 Flash | `deepseek-ai/DeepSeek-V4.1-Flash-1214` | Together |
| Muse Spark | `meta-models/Muse-Spark-Open-816B-A42B` | Together |
| Muse Glimmer | `meta-models/Muse-Glimmer-30B` | Together |
| Kimi K3.1 Pro | `moonshotai/Kimi-K3.1-Pro` | Together |
| GLM-5.3-Flash | `zai-org/GLM-5.3-Flash` | Together |
| Inkling 2 Small | `thinkingmachines/Inkling-2-Small` | Together |
| glimpse 1.0 | `elorian-labs/glimpse-1.0` | Together |
| Hy4 | `tencent/Hy4` | Together |
| MiniMax M3.1 Flash | `MiniMaxAI/MiniMax-M3.1-Flash` | Together |
| Nemotron 3.5 Super VL | `nvidia/NVIDIA-Nemotron-3.5-Super-VL` | Together |
| Step 5 | `stepfun-ai/Step-5` | Together |
| Qwen3.5 9B | `Qwen/Qwen3.5-9B` | Together |

Not tried: Gemini, which the app recommends, and the models of OpenAI. `zai-org/GLM-5.3` without
"Flash" cannot see images.

## The hard book

*Crime Does Not Pay* 88 (1950), two pages, 28 lines, five speakers. Their names must be worked out from
what they say to each other, and one is a trap: "Alan" is the doctor, not the detective. Three rounds per
row, so 84 lines. Our short prompt (`prompt.txt`), pages in colour at 1568 pixels.

*Right*: the label fits that person, by name or by looks. *Misnamed*: the right person under another's
name. *Vague*: "man in hat". *Wrong*: somebody else. Cost is per hundred pages.

| Model | Effort | Cast list | Right | Misnamed | Vague | Wrong | Missing | Cost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Haiku 5.5 | medium | yes | 93% | 0 | 0 | 6 | 0 | about $0.30 |
| DeepSeek V4.1 Flash | default | yes | 93% | 0 | 0 | 5 | 1 | about $1.10 |
| Haiku 5.5 | low | yes | 87% | 0 | 0 | 11 | 0 | $0.27 |
| Sonnet 5.5 | low | yes | 87% | 0 | 0 | 10 | 1 | $1.94 |
| DeepSeek V4.1 Flash | low | yes | 87% | 0 | 0 | 9 | 2 | not noted |
| Sonnet 5.5 | medium | yes | 83% | 0 | 0 | 12 | 2 | about $2.70 |
| DeepSeek V4.1 Flash | default | no | 70% | 21 | 0 | 4 | 0 | $1.10 |
| Muse Spark | low | yes | 70% | 2 | 1 | 22 | 0 | about $1.20 |
| Inkling 2 Small | low | yes | 70% | 0 | 0 | 25 | 0 | not noted |
| Muse Spark | low | no | 67% | 12 | 2 | 14 | 0 | $1.19 |
| Kimi K3.1 Pro | low | yes | 60% | 1 | 0 | 33 | 0 | about $3.10 |
| Kimi K3.1 Pro | low | no | 60% | 20 | 0 | 14 | 0 | $3.15 |
| Haiku 5.5 | medium | no | 58% | 0 | 24 | 11 | 0 | $0.30 |
| Muse Glimmer | default | no | 58% | 0 | 2 | 33 | 0 | $0.90 |
| Sonnet 5.5 | low | no | 50% | 19 | 0 | 23 | 0 | $2.67 |
| glimpse 1.0 | default | no | 45% | 12 | 0 | 6 | 28 | $2.08 |
| GLM-5.3-Flash | low | yes | 45% | 0 | 5 | 41 | 0 | about $0.10 |
| Haiku 5.5 | low | no | 44% | 0 | 27 | 20 | 0 | $0.18 |
| Sonnet 5.5 | medium | no | 42% | 19 | 0 | 30 | 0 | $2.69 |
| Inkling 2 Small | default | no | 42% | 7 | 9 | 5 | 28 | $1.43 |
| GLM-5.3-Flash | low | no | 39% | 4 | 19 | 28 | 0 | $0.10 |
| GLM-5.3-Flash | high | no | 39% | 6 | 9 | 8 | 28 | $0.58 |
| GLM-5.3-Flash | default | either | 0% | 0 | 0 | 0 | 84 | $0.84 |

A cost with "about" is that of the same model without the cast list. Twenty-eight lines missing means
that one round of three came back empty: the model had spent its 32,000 tokens thinking.
GLM-5.3-Flash did that in every round at its default setting.

Colour against grey, without cast list, low effort: Haiku 44% against 36%, Sonnet 50% against 48%. A small
gain in the expected direction, too small to lean on.

## The easy book

*My Secret Marriage* 8 (1954), two pages in grey, 22 lines. Two leads who look nothing alike, a waiter, and
two drivers told apart only by hat and cap. Two or three rounds per row.

| Model | Effort | Prompt | Right | Word for word |
| --- | --- | --- | --- | --- |
| Sonnet 5.5 | low, medium, high | short | 100% | 100% |
| DeepSeek V4.1 Flash | default | short | 100% | 98% |
| Sonnet 5.5 | high | the app's | 98% | 98% |
| Muse Spark | default | short | 98% | 100% |
| Kimi K3.1 Pro | default | short | 95% | 100% |
| GLM-5.3-Flash | default | short | 93% | 98% |
| MiniMax M3.1 Flash | default | short | 93% | 98% |
| Muse Glimmer | default | short | 93% | 95% |
| glimpse 1.0 | default | short | 93% | 98% |
| Haiku 5.5 | low | short | 91% | 100% |
| Haiku 5.5 | medium | short | 91% | 100% |
| Inkling 2 Small | default | short | 91% | 98% |
| Haiku 5.5 | high | short | 89% | 100% |
| Step 5 | default | short | 80% | 75% |
| Haiku 5.5 | medium | the app's | 77% | 100% |
| Nemotron 3.5 Super VL | default | short | 73% | 89% |
| Haiku 5.5 | extra high | short | 64% | 74% |
| Qwen3.5 9B | default | short | 27% | 39% |
| Hy4 | default | short | 0% | 0% |

Sending the page at its full 1680 x 2502 pixels instead of 1568 high made no visible difference here.

One thing this score does not count: an unknown dark-haired woman watches the couple from the foreground.
Sonnet always saw a stranger (14 of 14 scripts), glimpse too (6 of 6), GLM-5.3-Flash nearly always (7 of 8),
Kimi more often than not (5 of 8). Haiku turned her into the heroine in 7 of 19 scripts, Muse Spark in 7
of 8, DeepSeek in 8 of 8.
That is a different story, so the description needs a check of its own.

## How far this goes

Two books and four pages, all American and from the fifties. Manga is not in it. Differences of a few
percent are chance: the same model on the same pages varies that much between rounds. Our cast list was
written by somebody who had read the pages, and says outright that the doctor is called Alan; a list made
from a fan page or by a reader will be less exact. The known lines were written down before the first
script was read. One line per book was left out because the drawing itself does not settle who speaks.

## Do it again

    set ANTHROPIC_API_KEY=...
    set TOGETHER_API_KEY=...
    python -m quality.run crime claude-haiku-5-5 --effort medium --cast --rounds 3

The scripts land in `quality/out/`, which stays out of git. A new book is a file in `books/`: its pages, its
people, and every line with its speaker. The pages themselves are fetched from the Internet Archive.
