# How well models read a comic

Two books with pages whose every line and speaker we wrote down beforehand. Measured on 18 December 2026.

- Copying the words is solved. Knowing who speaks is not: 70% at best on a hard page, mostly about half.
- A cast list, five lines about who is in the story, helps more than a better model. It took Claude Haiku 5.5
  from 58% to 93%, for about 30 dollar cents per hundred pages.
- More thinking helps some models and ruins others.
- An easy page proves nothing: GLM-5.3-Flash did well on one and worst on the other.

## Models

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

Not tried: Gemini and OpenAI. `zai-org/GLM-5.3` without "Flash" cannot see.

## The hard book

*Crime Does Not Pay* 88 (1950): two pages, 28 lines, five speakers whose names must be worked out from the
talk. Three rounds, our short prompt (`prompt.txt`), colour, 1568 pixels.

*Right*: fits the person by name or looks. *Misnamed*: the right person, another's name. *Vague*: "man in
hat". *Wrong*: somebody else. Cost per hundred pages; "about" is the cost without the cast list.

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

28 missing is one round of three without an answer: all 32,000 tokens went to thinking.

## The easy book

*My Secret Marriage* 8 (1954): two pages in grey, 22 lines. Two or three rounds.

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

The descriptions are not in this score. An unknown woman in the foreground became the heroine in 8 of 8
scripts of DeepSeek, 7 of 8 of Muse Spark and 7 of 19 of Haiku; never with Sonnet (14) or glimpse (6).

## A story instead of a list

*Crime Does Not Pay* 88 once more: pages n6 and n7 retold, with n4 and n5 along to know what went before. 19
December 2026, 26 attempts, about two dollars. Read against the pages on six places where a reader goes wrong:
who says goodbye, what is thought and not said, who carries whom, who calls from the balcony, who cries out
below, and whether a gun strikes or fires.

- The prompt makes it live, the model makes it right. The prompt the app had gave a list of panels with Sonnet
  5.5 and with Opus 5.5. The one that became `data/prompts/story.txt` gave a story with every model.
- Tell it from the pages at once, and not from a script. Opus 5.5 had the first five places right in 9 of 9,
  with a cast list or without, at low effort too. The gun fired in 3 of those 9, and it was used as a club.
- From a script with four mistakes all four came back, and in a story nobody notices them.
- Sonnet 5.5 gave the goodbye to the butler in 3 of 3. Haiku 5.5 makes things up: smells, sounds, a trellis.

Then through the app itself, Opus 5.5, the same day: the crime comic (n4 to n9, in two requests), *Pepper & Carrot*
6 by David Revoy (six pages in colour, no narrator) and *Balloon Dream* from the OpenMantra set (eight pages of
manga in Japanese).

- The second request goes on in the voice, person and tense of the first.
- The place "before you write what somebody does, look at the pictures before and after it" is for: the gun struck in
  8 of 8.
- "The page as a whole" gives a voice of its own to each: dry and quick for the crime comic, light for the witches.
  It is never named. Of 13 tellings none said panel, page or caption.
- The last row of n5 goes wrong nearly always: two lines of people who are drawn very small go to the wrong one, each
  in 7 of 8. "Check whether this person would say that" changed nothing and is out again.
- A scroll with a curled end was a horn in 5 of 5, whatever the prompt said.
- Stress became asterisks, up to 100 in six pages, until the prompt said that a screen reader reads them aloud.
- It adds small things: feathers that fly up, a gun in the back that is drawn a step away.
- $2.50 to $6 per hundred pages, four to a request.

### The comic as a whole

A request sees four pages. Two comics of ten pages each, told by Opus 5.5 with a look at the whole before and after.

- Before: a page of direction by somebody who had seen everything, sent along with every request. It said that the
  man with the gun fires, and so he did, against 0 of 8 without it. The two lines on n5 stayed wrong. A mistake
  made beforehand is in all that follows, so this is not the way.
- Afterwards: `check_story.txt`, with all the pages and all the text. It answers with the words to replace. 22
  changes in three runs, each looked up on the pages: one was about a file name, one a matter of taste, the others
  right, and none made it worse.
- It finds what only the whole shows: a man in blue on the first page and in green later, a narrator who calls
  himself by his name, a skeleton that had feathers all along, the same comparison twice.
- It does not find the two lines on n5, in two runs, nor the horn.
- $0.19 to $0.24 for ten pages, on top of $0.33 to $0.50 for the telling.

Read by somebody who knew what to look for. Not in `quality.run` yet.

## Limits

For the script: four American pages from the fifties, no manga. A few percent is chance. Our cast list was written by
somebody who had read the pages.

## Do it again

    set ANTHROPIC_API_KEY=...
    python -m quality.run crime claude-haiku-5-5 --effort medium --cast --rounds 3

Scripts land in `quality/out/`. A new book is a file in `books/`.
