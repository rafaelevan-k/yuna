# 🤖 Revs Personal AI Assistant — Yuna

**Revs Personal AI Assistant (Yuna)** adalah **AI pribadi berbasis Local LLM** yang dirancang sebagai:

- 🤝 Partner berpikir & interaksi harian
- 💻 Asisten coding multi-bahasa & multi-framework
- 🧠 AI yang memahami konteks project melalui source code (RAG)

Project ini dikembangkan dengan fokus pada:

> **kontrol penuh, privasi, dan pemahaman konteks nyata**, bukan sekadar chatbot.

---

## ✨ Tentang Yuna

Yuna memiliki **dua mode utama**:

### 🗣️ Yuna (chat)

- Interaksi sehari-hari
- Diskusi ide, perencanaan, refleksi
- Jawaban fleksibel dan natural

### 💻 Yuna (code)

- Asisten coding yang presisi
- Analisis source code project
- Cocok untuk:
  - Backend / frontend development
  - Multi bahasa pemrograman
  - Multi framework
  - Refactoring & architectural reasoning

> Mode coding **tidak terbatas pada satu framework** dan dirancang agar scalable ke berbagai stack teknologi.

---

## 🚀 Fitur Utama

- 🔌 **Local LLM (Offline)**
  - Berjalan 100% lokal menggunakan Ollama
  - Tidak bergantung pada cloud API

- 🧠 **Dual AI Mode**
  - Chat mode → conversational
  - Coding mode → technical & structured

- 📚 **Retrieval Augmented Generation (RAG)**
  - Membaca & memahami source code project
  - Jawaban berbasis file asli, bukan asumsi

- 🗃️ **Memory System (SQLite)**
  - Riwayat percakapan tersimpan
  - Fondasi untuk personalization

- 🛑 **Anti-Hallucination Guard**
  - Context hanya diambil jika relevan
  - AI jujur jika data tidak ditemukan

---

## 🛠️ Tech Stack

- **Python 3.10+**
- **Ollama** (Local LLM runtime)
- **LangChain**
- **FAISS** (Vector similarity search)
- **Sentence Transformers**
- **SQLite**
- CLI-based interface (extensible)

---

## ⚙️ Setup & Installation

### 1️⃣ Clone Repository

```bash
git clone https://github.com/username/Yuna-Personal-AI-Assistant.git
cd Yuna-Personal-AI-Assistant

2️⃣ Virtual Environment
python -m venv venv
venv\Scripts\activate

3️⃣ Install Dependencies
pip install -r requirements.txt

4️⃣ Jalankan Ollama Model
ollama run llama3:8b
ollama run deepseek-coder:6.7b

▶️ Menjalankan Yuna
python -m ai_core.main

Pilih mode:
Mode (chat/coding):

chat → Yuna (chat)
coding → Yuna (code)

📚 Project Awareness (RAG)

Yuna dapat memahami source code project melalui proses indexing.

🔍 Index Project
python -m rag.indexer


Masukkan path project:

E:\Project\YourApp


Output:

✅ Indexed XXXX files

🧪 Contoh Pertanyaan Coding
Apakah project ini menggunakan API?
Arsitektur ini sebaiknya dipisah ke layer mana?
Controller mana yang paling kompleks?
Apakah ada potensi code smell di sini?


Jawaban akan berdasarkan source code aktual, bukan tebakan.

🧠 Filosofi Desain

❌ Tidak selalu menjawab jika tidak tahu

📌 Mengutamakan konteks nyata

🧩 Modular & extensible

🔒 Privasi diutamakan (local-first)

🗺️ Roadmap

🔍 Multi-file contextual reasoning

🧠 Confidence scoring RAG

🏷️ Source attribution (file & path)

🔌 Editor integration (VS Code)

⏰ Personal assistant tools (reminder, planning)

👤 Author

Rafael Evan Kristanto
Information Systems Student at UKDW
Exploring Front-End Web Development, Local AI, Software Engineering, and Intelligent Systems
```
