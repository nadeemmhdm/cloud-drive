# Local AI assistant (optional)

Without a model, tickets are answered from the built-in help articles and approved knowledge articles.
With a model, a local [llama.cpp](https://github.com/ggml-org/llama.cpp) server writes the answer from those same texts.
It receives only the ticket conversation and help text, and cannot read files or run commands.

1. Get `llama-server` for your platform and a small GGUF model, for example Qwen2.5 0.5B Instruct Q4.
   Read the model's licence, and copy its SHA-256 from the publisher's download page.
2. Linux: `sudo clouddrive ai setup --server /opt/llama/llama-server --model /opt/llama/model.gguf --sha256 <hash>`
   Other systems: run `llama-server -m model.gguf --host 127.0.0.1 --port 8081` yourself.
3. Enable it in Admin Portal > Settings.

The service has a memory limit of about a third of RAM, so a crash or overload does not stop file storage.
RAM use and answer quality have **not been benchmarked**; check with `systemctl status clouddrive-ai` on your hardware.
