from langchain_ollama import OllamaLLM

# Model untuk chat harian
chat_llm = OllamaLLM(
    model="llama3:8b",
    temperature=0.7
)

# Model khusus coding
coding_llm = OllamaLLM(
    model="deepseek-coder:6.7b",
    temperature=0.2
)