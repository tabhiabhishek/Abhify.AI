<!-- Copied from build/voice-bench/report.md (packaging/voice/voice_bench.py, 2026-12-29). Synthetic English only; the real-speech dataset is missing. -->
# Abhify.AI voice benchmark (Windows, faster-whisper)

- Run: 2026-12-29 14:37 (10.3.0-dev.1 synthetic)
- Platform: Windows 10 (10.0.22631)
- CPU: Intel(R) Xeon(R) E-2288G CPU @ 3.70GHz (8 cores / 16 threads)
- RAM: 15.8 GB
- GPU: NVIDIA RTX A2000 12GB, 12282 MiB, 581.42
- Python 3.11.9, faster-whisper 1.2.1
- Dataset kind: **SYNTHETIC**
- SYNTHETIC clips per language: en: 32
- Models: tiny: not installed (not in any local cache; nothing was downloaded); base: installed (default user cache C:\Users\Administrator\.cache\huggingface\hub); small: installed (default user cache C:\Users\Administrator\.cache\huggingface\hub); medium: not installed (not in any local cache; nothing was downloaded); large-v3: not installed (not in any local cache; nothing was downloaded)

> **Missing: real recorded English/Hindi/Hinglish clips (no --clips folder given). No accuracy result for real speech exists yet.**

> **SYNTHETIC voice (Windows System.Speech) - not representative of real speech; NOT an accuracy result.** Voices: Microsoft David Desktop, Microsoft Zira Desktop. Hindi: not available: no Hindi (hi-IN) System.Speech voice is installed. Hinglish: not synthesized (no meaningful synthetic voice for romanized Hindi).

## Speed and resources

| Model | Device | Compute | Load s | Clips | Median latency s | p90 s | First clip s | First segment (median) s | RTF | Peak RAM MB | CPU % (mean, of one core) | GPU |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base | cpu | int8 | 1.07 | 32 | 1.424 | 1.832 | 2.358 | 1.424 | 0.385 | 324 | 232 | not used by this run (whole card: util mean 14% / max 44%, mem max 888 MB) |
| base | cuda | float16 | 1.36 | 32 | 0.122 | 0.159 | 1.732 | 0.122 | 0.046 | 672 | 45 | util mean 34% / max 63%, mem max 1230 MB |
| small | cpu | int8 | 2.64 | 32 | 3.917 | 4.278 | 3.804 | 3.917 | 1.009 | 694 | 320 | not used by this run (whole card: util mean 5% / max 9%, mem max 867 MB) |
| small | cuda | float16 | 2.37 | 32 | 0.264 | 0.286 | 2.273 | 0.263 | 0.083 | 672 | 51 | util mean 61% / max 94%, mem max 1691 MB |

Latency = whole clip from the transcribe call to the last segment (model already loaded); RTF = total processing seconds / total audio seconds; peak RAM = the benchmark process's peak working set (model + audio + Python).

## Accuracy on REAL speech

Missing: real recorded English/Hindi/Hinglish clips (no --clips folder given). No accuracy result for real speech exists yet.

## Synthetic voice WER/CER (synthetic voice — not representative of real speech)

These numbers only show that the pipeline works end to end. Clean, evenly paced TTS is far easier than a person speaking; do NOT compare them with real-speech results or use them to choose a model.

Corpus-level WER/CER on synthetic clips:

| Model | Device | Clips | WER | CER | Ref words | S / I / D |
|---|---|---|---|---|---|---|
| base | cpu | 32 | 5.6% | 3.3% | 302 | 9 / 5 / 3 |
| base | cuda | 32 | 5.6% | 3.3% | 302 | 9 / 5 / 3 |
| small | cpu | 32 | 3.0% | 1.8% | 302 | 5 / 2 / 2 |
| small | cuda | 32 | 3.0% | 1.8% | 302 | 5 / 2 / 2 |

By language and category:

| Model | Device | Group | Clips | WER | CER |
|---|---|---|---|---|---|
| base | cpu | lang=en | 32 | 5.6% | 3.3% |
| base | cpu | category=command | 8 | 9.5% | 9.1% |
| base | cpu | category=dictation | 2 | 0.0% | 0.0% |
| base | cpu | category=names | 6 | 0.0% | 0.0% |
| base | cpu | category=question | 6 | 0.0% | 0.0% |
| base | cpu | category=technical | 10 | 11.1% | 3.7% |
| base | cuda | lang=en | 32 | 5.6% | 3.3% |
| base | cuda | category=command | 8 | 9.5% | 9.1% |
| base | cuda | category=dictation | 2 | 0.0% | 0.0% |
| base | cuda | category=names | 6 | 0.0% | 0.0% |
| base | cuda | category=question | 6 | 0.0% | 0.0% |
| base | cuda | category=technical | 10 | 11.1% | 3.7% |
| small | cpu | lang=en | 32 | 3.0% | 1.8% |
| small | cpu | category=command | 8 | 5.4% | 5.9% |
| small | cpu | category=dictation | 2 | 0.0% | 0.0% |
| small | cpu | category=names | 6 | 0.0% | 0.0% |
| small | cpu | category=question | 6 | 0.0% | 0.0% |
| small | cpu | category=technical | 10 | 5.6% | 1.4% |
| small | cuda | lang=en | 32 | 3.0% | 1.8% |
| small | cuda | category=command | 8 | 5.4% | 5.9% |
| small | cuda | category=dictation | 2 | 0.0% | 0.0% |
| small | cuda | category=names | 6 | 0.0% | 0.0% |
| small | cuda | category=question | 6 | 0.0% | 0.0% |
| small | cuda | category=technical | 10 | 5.6% | 1.4% |

## Per clip

| Model | Device | Clip | Kind | Lang | Latency s | RTF | WER | Reference | Recognized |
|---|---|---|---|---|---|---|---|---|---|
| base | cpu | en-cmd-01-sapi-david | synthetic | en | 2.358 | 0.750 | 33.3% | Abhi, open my notes from yesterday. | I'll be. Open my notes from yesterday. |
| base | cpu | en-cmd-01-sapi-zira | synthetic | en | 1.720 | 0.524 | 16.7% | Abhi, open my notes from yesterday. | Open my notes from yesterday. |
| base | cpu | en-cmd-02-sapi-david | synthetic | en | 1.795 | 0.538 | 20.0% | Set a reminder to call the bank at five thirty. | Set a reminder to call the bank at 530. |
| base | cpu | en-cmd-02-sapi-zira | synthetic | en | 1.832 | 0.536 | 20.0% | Set a reminder to call the bank at five thirty. | Set a reminder to call the bank at 5.30. |
| base | cpu | en-cmd-03-sapi-david | synthetic | en | 2.196 | 0.603 | 0.0% | Play the next song and turn the volume down a little. | Play the next song and turn the volume down a little. |
| base | cpu | en-cmd-03-sapi-zira | synthetic | en | 1.876 | 0.538 | 0.0% | Play the next song and turn the volume down a little. | Play the next song and turn the volume down a little. |
| base | cpu | en-cmd-04-sapi-david | synthetic | en | 1.465 | 0.358 | 0.0% | Create a task called finish the project report by Friday. | Create a task called finish the project report by Friday. |
| base | cpu | en-cmd-04-sapi-zira | synthetic | en | 1.472 | 0.353 | 0.0% | Create a task called finish the project report by Friday. | Create a task called finish the project report by Friday. |
| base | cpu | en-qst-01-sapi-david | synthetic | en | 1.589 | 0.480 | 0.0% | What is the weather going to be like tomorrow morning? | What is the weather going to be like tomorrow morning? |
| base | cpu | en-qst-01-sapi-zira | synthetic | en | 1.454 | 0.456 | 0.0% | What is the weather going to be like tomorrow morning? | What is the weather going to be like tomorrow morning? |
| base | cpu | en-qst-02-sapi-david | synthetic | en | 1.496 | 0.342 | 0.0% | Which one is faster, the small model or the medium model? | Which one is faster? The small model or the medium model? |
| base | cpu | en-qst-02-sapi-zira | synthetic | en | 1.498 | 0.350 | 0.0% | Which one is faster, the small model or the medium model? | Which one is faster? The small model or the medium model? |
| base | cpu | en-qst-03-sapi-david | synthetic | en | 1.536 | 0.459 | 0.0% | How do I change the speech model in settings? | How do I change the speech model in settings? |
| base | cpu | en-qst-03-sapi-zira | synthetic | en | 1.579 | 0.471 | 0.0% | How do I change the speech model in settings? | How do I change the speech model in settings? |
| base | cpu | en-tec-01-sapi-david | synthetic | en | 1.391 | 0.366 | 0.0% | Explain the difference between PyTorch and TensorFlow. | Explain the difference between PyTorch and TensorFlow. |
| base | cpu | en-tec-01-sapi-zira | synthetic | en | 1.419 | 0.376 | 0.0% | Explain the difference between PyTorch and TensorFlow. | Explain the difference between PyTorch and TensorFlow. |
| base | cpu | en-tec-02-sapi-david | synthetic | en | 1.366 | 0.363 | 12.5% | Deploy the service on Kubernetes with three replicas. | Deploy the service on Cabernets with three replicas. |
| base | cpu | en-tec-02-sapi-zira | synthetic | en | 1.300 | 0.343 | 37.5% | Deploy the service on Kubernetes with three replicas. | Deploy the service on Cuba or Nets with three replicas. |
| base | cpu | en-tec-03-sapi-david | synthetic | en | 1.274 | 0.340 | 22.2% | Build an agent with LangGraph that calls two tools. | Build an agent with Lang graph that calls two tools. |
| base | cpu | en-tec-03-sapi-zira | synthetic | en | 1.346 | 0.369 | 22.2% | Build an agent with LangGraph that calls two tools. | Build an agent with Leng Graph that calls two tools. |
| base | cpu | en-tec-04-sapi-david | synthetic | en | 1.430 | 0.303 | 8.3% | Train a random forest with scikit-learn and plot the confusion matrix. | Train a random forest with psychic learn and plot the confusion matrix. |
| base | cpu | en-tec-04-sapi-zira | synthetic | en | 1.340 | 0.293 | 8.3% | Train a random forest with scikit-learn and plot the confusion matrix. | Train a random forest with psychic learn and plot the confusion matrix. |
| base | cpu | en-tec-05-sapi-david | synthetic | en | 1.335 | 0.273 | 0.0% | Retrieval augmented generation finds passages before the model answers. | Retrieval augmented generation finds passages before the model answers. |
| base | cpu | en-tec-05-sapi-zira | synthetic | en | 1.295 | 0.263 | 0.0% | Retrieval augmented generation finds passages before the model answers. | Retrieval augmented generation finds passages before the model answers. |
| base | cpu | en-nam-01-sapi-david | synthetic | en | 1.253 | 0.337 | 0.0% | Abhify is my personal assistant on this computer. | Abhify is my personal assistant on this computer. |
| base | cpu | en-nam-01-sapi-zira | synthetic | en | 1.302 | 0.357 | 0.0% | Abhify is my personal assistant on this computer. | Abhify is my personal assistant on this computer. |
| base | cpu | en-nam-02-sapi-david | synthetic | en | 1.335 | 0.385 | 0.0% | Send the notes to Priya Sharma and Rahul Verma. | Send the notes to Priya Sharma and Rahul Verma. |
| base | cpu | en-nam-02-sapi-zira | synthetic | en | 1.298 | 0.374 | 0.0% | Send the notes to Priya Sharma and Rahul Verma. | Send the notes to Priya Sharma and Rahul Verma. |
| base | cpu | en-nam-03-sapi-david | synthetic | en | 1.295 | 0.356 | 0.0% | Book a train from Bengaluru to Hyderabad on Monday. | Book a train from Bengaluru to Hyderabad on Monday. |
| base | cpu | en-nam-03-sapi-zira | synthetic | en | 1.330 | 0.359 | 0.0% | Book a train from Bengaluru to Hyderabad on Monday. | Book a train from Bengaluru to Hyderabad on Monday. |
| base | cpu | en-dic-01-sapi-david | synthetic | en | 1.547 | 0.276 | 0.0% | Meeting summary: the budget was approved, and the launch moves to next month. | Meeting summary, the budget was approved, and the launch moves to next month. |
| base | cpu | en-dic-01-sapi-zira | synthetic | en | 1.271 | 0.238 | 0.0% | Meeting summary: the budget was approved, and the launch moves to next month. | Meeting summary, the budget was approved, and the launch moves to next month. |
| base | cuda | en-cmd-01-sapi-david | synthetic | en | 1.732 | 0.551 | 33.3% | Abhi, open my notes from yesterday. | I'll be. Open my notes from yesterday. |
| base | cuda | en-cmd-01-sapi-zira | synthetic | en | 0.132 | 0.040 | 16.7% | Abhi, open my notes from yesterday. | Open my notes from yesterday. |
| base | cuda | en-cmd-02-sapi-david | synthetic | en | 0.130 | 0.039 | 20.0% | Set a reminder to call the bank at five thirty. | Set a reminder to call the bank at 530. |
| base | cuda | en-cmd-02-sapi-zira | synthetic | en | 0.119 | 0.035 | 20.0% | Set a reminder to call the bank at five thirty. | Set a reminder to call the bank at 530. |
| base | cuda | en-cmd-03-sapi-david | synthetic | en | 0.123 | 0.034 | 0.0% | Play the next song and turn the volume down a little. | Play the next song and turn the volume down a little. |
| base | cuda | en-cmd-03-sapi-zira | synthetic | en | 0.120 | 0.034 | 0.0% | Play the next song and turn the volume down a little. | Play the next song and turn the volume down a little. |
| base | cuda | en-cmd-04-sapi-david | synthetic | en | 0.145 | 0.035 | 0.0% | Create a task called finish the project report by Friday. | Create a task called finish the project report by Friday. |
| base | cuda | en-cmd-04-sapi-zira | synthetic | en | 0.120 | 0.029 | 0.0% | Create a task called finish the project report by Friday. | Create a task called finish the project report by Friday. |
| base | cuda | en-qst-01-sapi-david | synthetic | en | 0.137 | 0.041 | 0.0% | What is the weather going to be like tomorrow morning? | What is the weather going to be like tomorrow morning? |
| base | cuda | en-qst-01-sapi-zira | synthetic | en | 0.112 | 0.035 | 0.0% | What is the weather going to be like tomorrow morning? | What is the weather going to be like tomorrow morning? |
| base | cuda | en-qst-02-sapi-david | synthetic | en | 0.173 | 0.040 | 0.0% | Which one is faster, the small model or the medium model? | Which one is faster? The small model or the medium model? |
| base | cuda | en-qst-02-sapi-zira | synthetic | en | 0.118 | 0.028 | 0.0% | Which one is faster, the small model or the medium model? | Which one is faster? The small model or the medium model? |
| base | cuda | en-qst-03-sapi-david | synthetic | en | 0.107 | 0.032 | 0.0% | How do I change the speech model in settings? | How do I change the speech model in settings? |
| base | cuda | en-qst-03-sapi-zira | synthetic | en | 0.159 | 0.048 | 0.0% | How do I change the speech model in settings? | How do I change the speech model in settings? |
| base | cuda | en-tec-01-sapi-david | synthetic | en | 0.115 | 0.030 | 0.0% | Explain the difference between PyTorch and TensorFlow. | Explain the difference between PyTorch and TensorFlow. |
| base | cuda | en-tec-01-sapi-zira | synthetic | en | 0.118 | 0.031 | 0.0% | Explain the difference between PyTorch and TensorFlow. | Explain the difference between PyTorch and TensorFlow. |
| base | cuda | en-tec-02-sapi-david | synthetic | en | 0.126 | 0.034 | 12.5% | Deploy the service on Kubernetes with three replicas. | Deploy the service on Cabernets with three replicas. |
| base | cuda | en-tec-02-sapi-zira | synthetic | en | 0.119 | 0.031 | 37.5% | Deploy the service on Kubernetes with three replicas. | Deploy the service on Cuba or Nets with three replicas. |
| base | cuda | en-tec-03-sapi-david | synthetic | en | 0.122 | 0.033 | 22.2% | Build an agent with LangGraph that calls two tools. | Build an agent with Lang graph that calls two tools. |
| base | cuda | en-tec-03-sapi-zira | synthetic | en | 0.121 | 0.033 | 22.2% | Build an agent with LangGraph that calls two tools. | Build an agent with Leng Graph that calls two tools. |
| base | cuda | en-tec-04-sapi-david | synthetic | en | 0.121 | 0.026 | 8.3% | Train a random forest with scikit-learn and plot the confusion matrix. | Train a random forest with psychic learn and plot the confusion matrix. |
| base | cuda | en-tec-04-sapi-zira | synthetic | en | 0.122 | 0.027 | 8.3% | Train a random forest with scikit-learn and plot the confusion matrix. | Train a random forest with psychic learn and plot the confusion matrix. |
| base | cuda | en-tec-05-sapi-david | synthetic | en | 0.149 | 0.030 | 0.0% | Retrieval augmented generation finds passages before the model answers. | Retrieval augmented generation finds passages before the model answers. |
| base | cuda | en-tec-05-sapi-zira | synthetic | en | 0.187 | 0.038 | 0.0% | Retrieval augmented generation finds passages before the model answers. | Retrieval augmented generation finds passages before the model answers. |
| base | cuda | en-nam-01-sapi-david | synthetic | en | 0.122 | 0.033 | 0.0% | Abhify is my personal assistant on this computer. | Abhify is my personal assistant on this computer. |
| base | cuda | en-nam-01-sapi-zira | synthetic | en | 0.116 | 0.032 | 0.0% | Abhify is my personal assistant on this computer. | Abhify is my personal assistant on this computer. |
| base | cuda | en-nam-02-sapi-david | synthetic | en | 0.124 | 0.036 | 0.0% | Send the notes to Priya Sharma and Rahul Verma. | Send the notes to Priya Sharma and Rahul Verma. |
| base | cuda | en-nam-02-sapi-zira | synthetic | en | 0.121 | 0.035 | 0.0% | Send the notes to Priya Sharma and Rahul Verma. | Send the notes to Priya Sharma and Rahul Verma. |
| base | cuda | en-nam-03-sapi-david | synthetic | en | 0.115 | 0.032 | 0.0% | Book a train from Bengaluru to Hyderabad on Monday. | Book a train from Bengaluru to Hyderabad on Monday. |
| base | cuda | en-nam-03-sapi-zira | synthetic | en | 0.118 | 0.032 | 0.0% | Book a train from Bengaluru to Hyderabad on Monday. | Book a train from Bengaluru to Hyderabad on Monday. |
| base | cuda | en-dic-01-sapi-david | synthetic | en | 0.146 | 0.026 | 0.0% | Meeting summary: the budget was approved, and the launch moves to next month. | Meeting summary, the budget was approved, and the launch moves to next month. |
| base | cuda | en-dic-01-sapi-zira | synthetic | en | 0.134 | 0.025 | 0.0% | Meeting summary: the budget was approved, and the launch moves to next month. | Meeting summary, the budget was approved, and the launch moves to next month. |
| small | cpu | en-cmd-01-sapi-david | synthetic | en | 3.804 | 1.209 | 0.0% | Abhi, open my notes from yesterday. | Abhi, open my notes from yesterday. |
| small | cpu | en-cmd-01-sapi-zira | synthetic | en | 3.968 | 1.208 | 0.0% | Abhi, open my notes from yesterday. | Abhi, open my notes from yesterday |
| small | cpu | en-cmd-02-sapi-david | synthetic | en | 3.790 | 1.137 | 20.0% | Set a reminder to call the bank at five thirty. | Set a reminder to call the bank at 5.30 |
| small | cpu | en-cmd-02-sapi-zira | synthetic | en | 3.875 | 1.133 | 20.0% | Set a reminder to call the bank at five thirty. | Set a reminder to call the bank at 5.30 |
| small | cpu | en-cmd-03-sapi-david | synthetic | en | 3.624 | 0.996 | 0.0% | Play the next song and turn the volume down a little. | Play the next song and turn the volume down a little. |
| small | cpu | en-cmd-03-sapi-zira | synthetic | en | 4.113 | 1.179 | 0.0% | Play the next song and turn the volume down a little. | Play the next song and turn the volume down a little. |
| small | cpu | en-cmd-04-sapi-david | synthetic | en | 3.645 | 0.891 | 0.0% | Create a task called finish the project report by Friday. | Create a task called finish the project report by Friday. |
| small | cpu | en-cmd-04-sapi-zira | synthetic | en | 3.735 | 0.897 | 0.0% | Create a task called finish the project report by Friday. | Create a task called Finish the project report by Friday. |
| small | cpu | en-qst-01-sapi-david | synthetic | en | 3.945 | 1.192 | 0.0% | What is the weather going to be like tomorrow morning? | What is the weather going to be like tomorrow morning? |
| small | cpu | en-qst-01-sapi-zira | synthetic | en | 4.128 | 1.294 | 0.0% | What is the weather going to be like tomorrow morning? | What is the weather going to be like tomorrow morning? |
| small | cpu | en-qst-02-sapi-david | synthetic | en | 4.058 | 0.928 | 0.0% | Which one is faster, the small model or the medium model? | Which one is faster, the small model or the medium model? |
| small | cpu | en-qst-02-sapi-zira | synthetic | en | 3.749 | 0.876 | 0.0% | Which one is faster, the small model or the medium model? | Which one is faster, the small model or the medium model? |
| small | cpu | en-qst-03-sapi-david | synthetic | en | 3.636 | 1.085 | 0.0% | How do I change the speech model in settings? | How do I change the speech model in settings? |
| small | cpu | en-qst-03-sapi-zira | synthetic | en | 3.728 | 1.113 | 0.0% | How do I change the speech model in settings? | How do I change the speech model in settings? |
| small | cpu | en-tec-01-sapi-david | synthetic | en | 4.067 | 1.069 | 0.0% | Explain the difference between PyTorch and TensorFlow. | Explain the difference between PyTorch and TensorFlow |
| small | cpu | en-tec-01-sapi-zira | synthetic | en | 3.928 | 1.040 | 0.0% | Explain the difference between PyTorch and TensorFlow. | Explain the difference between PyTorch and TensorFlow |
| small | cpu | en-tec-02-sapi-david | synthetic | en | 3.960 | 1.052 | 0.0% | Deploy the service on Kubernetes with three replicas. | Deploy the service on Kubernetes with three replicas. |
| small | cpu | en-tec-02-sapi-zira | synthetic | en | 4.048 | 1.070 | 25.0% | Deploy the service on Kubernetes with three replicas. | Deploy the service on Cuba urnets with three replicas. |
| small | cpu | en-tec-03-sapi-david | synthetic | en | 4.054 | 1.082 | 11.1% | Build an agent with LangGraph that calls two tools. | Build an agent with Langraph that calls two tools. |
| small | cpu | en-tec-03-sapi-zira | synthetic | en | 3.686 | 1.011 | 22.2% | Build an agent with LangGraph that calls two tools. | Build an agent with Leng Graph that calls two tools. |
| small | cpu | en-tec-04-sapi-david | synthetic | en | 3.711 | 0.787 | 0.0% | Train a random forest with scikit-learn and plot the confusion matrix. | Train a random forest with scikit-learn and plot the confusion matrix. |
| small | cpu | en-tec-04-sapi-zira | synthetic | en | 3.742 | 0.820 | 0.0% | Train a random forest with scikit-learn and plot the confusion matrix. | Train a random forest with scikit-learn and plot the confusion matrix. |
| small | cpu | en-tec-05-sapi-david | synthetic | en | 4.278 | 0.874 | 0.0% | Retrieval augmented generation finds passages before the model answers. | Retrieval augmented generation finds passages before the model answers. |
| small | cpu | en-tec-05-sapi-zira | synthetic | en | 3.834 | 0.779 | 0.0% | Retrieval augmented generation finds passages before the model answers. | Retrieval augmented generation finds passages before the model answers. |
| small | cpu | en-nam-01-sapi-david | synthetic | en | 4.324 | 1.162 | 0.0% | Abhify is my personal assistant on this computer. | Abhify is my personal assistant on this computer. |
| small | cpu | en-nam-01-sapi-zira | synthetic | en | 3.667 | 1.006 | 0.0% | Abhify is my personal assistant on this computer. | Abhify is my personal assistant on this computer. |
| small | cpu | en-nam-02-sapi-david | synthetic | en | 4.222 | 1.218 | 0.0% | Send the notes to Priya Sharma and Rahul Verma. | Send the notes to Priya Sharma and Rahul Verma. |
| small | cpu | en-nam-02-sapi-zira | synthetic | en | 3.906 | 1.124 | 0.0% | Send the notes to Priya Sharma and Rahul Verma. | Send the notes to Priya Sharma and Rahul Verma. |
| small | cpu | en-nam-03-sapi-david | synthetic | en | 4.298 | 1.181 | 0.0% | Book a train from Bengaluru to Hyderabad on Monday. | Book a train from Bengaluru to Hyderabad on Monday. |
| small | cpu | en-nam-03-sapi-zira | synthetic | en | 3.790 | 1.023 | 0.0% | Book a train from Bengaluru to Hyderabad on Monday. | Book a train from Bengaluru to Hyderabad on Monday |
| small | cpu | en-dic-01-sapi-david | synthetic | en | 4.370 | 0.779 | 0.0% | Meeting summary: the budget was approved, and the launch moves to next month. | Meeting summary, the budget was approved, and the launch moves to next month. |
| small | cpu | en-dic-01-sapi-zira | synthetic | en | 4.042 | 0.758 | 0.0% | Meeting summary: the budget was approved, and the launch moves to next month. | Meeting summary, the budget was approved, and the launch moves to next month. |
| small | cuda | en-cmd-01-sapi-david | synthetic | en | 2.273 | 0.723 | 0.0% | Abhi, open my notes from yesterday. | Abhi, open my notes from yesterday. |
| small | cuda | en-cmd-01-sapi-zira | synthetic | en | 0.241 | 0.073 | 0.0% | Abhi, open my notes from yesterday. | Abhi, open my notes from yesterday |
| small | cuda | en-cmd-02-sapi-david | synthetic | en | 0.258 | 0.077 | 20.0% | Set a reminder to call the bank at five thirty. | Set a reminder to call the bank at 5.30 |
| small | cuda | en-cmd-02-sapi-zira | synthetic | en | 0.263 | 0.077 | 20.0% | Set a reminder to call the bank at five thirty. | Set a reminder to call the bank at 5.30 |
| small | cuda | en-cmd-03-sapi-david | synthetic | en | 0.277 | 0.076 | 0.0% | Play the next song and turn the volume down a little. | Play the next song and turn the volume down a little. |
| small | cuda | en-cmd-03-sapi-zira | synthetic | en | 0.241 | 0.069 | 0.0% | Play the next song and turn the volume down a little. | Play the next song and turn the volume down a little. |
| small | cuda | en-cmd-04-sapi-david | synthetic | en | 0.265 | 0.065 | 0.0% | Create a task called finish the project report by Friday. | Create a task called Finish the project report by Friday. |
| small | cuda | en-cmd-04-sapi-zira | synthetic | en | 0.269 | 0.065 | 0.0% | Create a task called finish the project report by Friday. | Create a task called Finish the project report by Friday. |
| small | cuda | en-qst-01-sapi-david | synthetic | en | 0.262 | 0.079 | 0.0% | What is the weather going to be like tomorrow morning? | What is the weather going to be like tomorrow morning? |
| small | cuda | en-qst-01-sapi-zira | synthetic | en | 0.243 | 0.076 | 0.0% | What is the weather going to be like tomorrow morning? | What is the weather going to be like tomorrow morning? |
| small | cuda | en-qst-02-sapi-david | synthetic | en | 0.268 | 0.061 | 0.0% | Which one is faster, the small model or the medium model? | Which one is faster, the small model or the medium model? |
| small | cuda | en-qst-02-sapi-zira | synthetic | en | 0.270 | 0.063 | 0.0% | Which one is faster, the small model or the medium model? | Which one is faster, the small model or the medium model? |
| small | cuda | en-qst-03-sapi-david | synthetic | en | 0.240 | 0.072 | 0.0% | How do I change the speech model in settings? | How do I change the speech model in settings? |
| small | cuda | en-qst-03-sapi-zira | synthetic | en | 0.239 | 0.071 | 0.0% | How do I change the speech model in settings? | How do I change the speech model in settings? |
| small | cuda | en-tec-01-sapi-david | synthetic | en | 0.255 | 0.067 | 0.0% | Explain the difference between PyTorch and TensorFlow. | Explain the difference between PyTorch and TensorFlow |
| small | cuda | en-tec-01-sapi-zira | synthetic | en | 0.250 | 0.066 | 0.0% | Explain the difference between PyTorch and TensorFlow. | Explain the difference between PyTorch and TensorFlow |
| small | cuda | en-tec-02-sapi-david | synthetic | en | 0.266 | 0.071 | 0.0% | Deploy the service on Kubernetes with three replicas. | Deploy the service on Kubernetes with three replicas. |
| small | cuda | en-tec-02-sapi-zira | synthetic | en | 0.282 | 0.074 | 25.0% | Deploy the service on Kubernetes with three replicas. | Deploy the service on Cuba urnets with three replicas. |
| small | cuda | en-tec-03-sapi-david | synthetic | en | 0.265 | 0.071 | 11.1% | Build an agent with LangGraph that calls two tools. | Build an agent with Langraph that calls two tools. |
| small | cuda | en-tec-03-sapi-zira | synthetic | en | 0.246 | 0.068 | 22.2% | Build an agent with LangGraph that calls two tools. | Build an agent with Leng Graph that calls two tools. |
| small | cuda | en-tec-04-sapi-david | synthetic | en | 0.265 | 0.056 | 0.0% | Train a random forest with scikit-learn and plot the confusion matrix. | Train a random forest with scikit-learn and plot the confusion matrix. |
| small | cuda | en-tec-04-sapi-zira | synthetic | en | 0.267 | 0.059 | 0.0% | Train a random forest with scikit-learn and plot the confusion matrix. | Train a random forest with scikit-learn and plot the confusion matrix. |
| small | cuda | en-tec-05-sapi-david | synthetic | en | 0.252 | 0.051 | 0.0% | Retrieval augmented generation finds passages before the model answers. | Retrieval augmented generation finds passages before the model answers. |
| small | cuda | en-tec-05-sapi-zira | synthetic | en | 0.248 | 0.051 | 0.0% | Retrieval augmented generation finds passages before the model answers. | Retrieval augmented generation finds passages before the model answers. |
| small | cuda | en-nam-01-sapi-david | synthetic | en | 0.253 | 0.068 | 0.0% | Abhify is my personal assistant on this computer. | Abhify is my personal assistant on this computer. |
| small | cuda | en-nam-01-sapi-zira | synthetic | en | 0.250 | 0.069 | 0.0% | Abhify is my personal assistant on this computer. | Abhify is my personal assistant on this computer. |
| small | cuda | en-nam-02-sapi-david | synthetic | en | 0.275 | 0.079 | 0.0% | Send the notes to Priya Sharma and Rahul Verma. | Send the notes to Priya Sharma and Rahul Verma. |
| small | cuda | en-nam-02-sapi-zira | synthetic | en | 0.266 | 0.076 | 0.0% | Send the notes to Priya Sharma and Rahul Verma. | Send the notes to Priya Sharma and Rahul Verma. |
| small | cuda | en-nam-03-sapi-david | synthetic | en | 0.287 | 0.079 | 0.0% | Book a train from Bengaluru to Hyderabad on Monday. | Book a train from Bengaluru to Hyderabad on Monday. |
| small | cuda | en-nam-03-sapi-zira | synthetic | en | 0.255 | 0.069 | 0.0% | Book a train from Bengaluru to Hyderabad on Monday. | Book a train from Bengaluru to Hyderabad on Monday. |
| small | cuda | en-dic-01-sapi-david | synthetic | en | 0.290 | 0.052 | 0.0% | Meeting summary: the budget was approved, and the launch moves to next month. | Meeting summary, the budget was approved, and the launch moves to next month. |
| small | cuda | en-dic-01-sapi-zira | synthetic | en | 0.286 | 0.054 | 0.0% | Meeting summary: the budget was approved, and the launch moves to next month. | Meeting summary, the budget was approved, and the launch moves to next month. |
