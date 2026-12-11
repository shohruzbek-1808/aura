Project: MILA

**Groq setup**
1. Create a Groq API key.

2. Add these values to `.env` in the project root:
```dotenv
GROQ_API_KEY=your_groq_api_key
GROQ_BASE_URL=https://api.groq.com/openai/v1
GROQ_MODEL=qwen/qwen3.8-27b
```

The `.env` file is ignored by Git. `GROQ_BASE_URL` and `GROQ_MODEL` are optional because the values above are used as defaults.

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
flask run --debug
```

Choose English, Russian, or Uzbek (Latin script) in Settings. The choice is
saved in your browser, and replies are text-only with speech playback disabled.

Mature Mode is also saved in your browser. When enabled, Mila can use playful,
 suggestive adult flirting and sensual romance, but she does not generate
 explicit sexual acts or graphic anatomy.


