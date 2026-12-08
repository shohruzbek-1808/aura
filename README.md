Project: MILA

**Setting up ollama**
1. Install ollama
Goto [Ollama downloads](https://ollama.com/download) for installation in supported platforms

2. Start Ollama
On Windows, launch the Ollama app from the Start menu; it runs in the background. If you use Ollama without the desktop app, start its server in a separate terminal and leave it open:
```bash
ollama serve
```

3. Install a model
This project defaults to [qwen3.5:4b](https://ollama.com/library/qwen3.5:4b). You can override the model by setting `AURA_MODEL` before starting Flask.
```bash
ollama pull qwen3.5:4b
```

**Run instructions**
1. Clone repository
```bash
git clone https://github.com/shohruzbek-1808/aura.git
```

2. cd to the directory
```bash
cd aura
```

3. Create new python virtual environment and activate it
```bash
python -m venv venv
```

*Activation*
- Windows (cmd)
```bash
venv/Scripts/activate
```

- Linux & MacOS (bash/zsh)
```bash
source venv/bin/activate
```

- Linux & MacOS (fish)
```fish
source venv/bin/activate.fish
```

4. Install dependencies
```bash
pip install -r requirements.txt
```

5. Running each day (Windows PowerShell)
```bash
.\venv\Scripts\Activate.ps1
ollama list
flask run --debug
```

Ollama must be running in the background while Aura is open. `ollama list` should show `qwen3.5:4b`; run `ollama pull qwen3.5:4b` once if it is missing. You do not need to run `ollama run` to use Aura.

Choose English or Russian from the selector beside the message box. The choice
is saved in your browser, and replies are text-only with speech playback disabled.


