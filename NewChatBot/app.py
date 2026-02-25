import os
import requests
import traceback
from flask import Flask, render_template, request, jsonify, session
from flask_cors import CORS
from dotenv import load_dotenv
from openai import OpenAI

# Load environment variables
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "default_secret_key")
CORS(app)

# Initialize API clients from environment
openai_api_key = os.getenv("OPENAI_API_KEY")
hf_api_token = os.getenv("HUGGINGFACE_API_TOKEN")

# Force print for debugging
def safe_slice(val, length=10):
    return f"{str(val)[:length]}..." if val else "None"

print(f"DEBUG: Loaded OpenAI Key: {safe_slice(openai_api_key)}")
print(f"DEBUG: Loaded HF Token: {safe_slice(hf_api_token)}")

client = None
if openai_api_key and str(openai_api_key).startswith("sk-"):
    try:
        client = OpenAI(api_key=openai_api_key)
    except Exception as e:
        print(f"ERROR: Failed to init OpenAI client: {e}")

def generate_hf_response(message, history, token):
    """Generate response using Hugging Face Router API (OpenAI-compatible)."""
    API_URL = "https://router.huggingface.co/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {token.strip()}",
        "Content-Type": "application/json"
    }
    
    # Using a high-performance Llama-3.1 model via the router
    model_id = "meta-llama/Llama-3.1-8B-Instruct"
    
    payload = {
        "model": model_id,
        "messages": [{"role": "system", "content": "You are ChatBoard AI, a helpful and friendly assistant."}] + history + [{"role": "user", "content": message}],
        "max_tokens": 512,
        "temperature": 0.7
    }

    try:
        response = requests.post(API_URL, headers=headers, json=payload, timeout=30)
        
        # Check for HTTP errors
        if response.status_code != 200:
            error_data = {}
            try:
                error_data = response.json()
                error_msg = error_data.get("error", "Unknown API error")
            except:
                error_msg = response.text or "Unknown response"
            
            if response.status_code == 403:
                return f"HF API Error (403): Access Denied. Please ensure your token has 'Inference' permissions and you have accepted the model terms at huggingface.co."
            
            return f"HF API Error ({response.status_code}): {error_msg}"

        result = response.json()
        if "choices" in result and len(result["choices"]) > 0:
            return result["choices"][0]["message"]["content"].strip()
            
        return "HF Error: Received unexpected response format from Hugging Face API (v10.0)."
    except requests.exceptions.Timeout:
        return "HF Error: Connection timed out."
    except Exception as e:
        return f"HF Error: {str(e)}"

@app.route("/")
def home():
    """Render the home page."""
    return render_template("index.html")

@app.route("/chat", methods=["POST"])
def chat():
    """Handle chat requests and return AI responses."""
    try:
        data = request.json
        user_message = data.get("message")
        provided_key = (data.get("apiKey") or "").strip()
        
        if not user_message:
            return jsonify({"error": "No message provided"}), 400

        # Initialize chat history in session
        if "history" not in session:
            session["history"] = []

        ai_reply = ""
        
        is_hf = provided_key.startswith("hf_") or (hf_api_token and hf_api_token.strip().startswith("hf_"))
        
        # 1. Check if provided key is OpenAI (or client initialized from env)
        if provided_key.startswith("sk-") or (not provided_key and client):
            active_client = OpenAI(api_key=provided_key) if provided_key else client
            response = active_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[{"role": "system", "content": "You are ChatBoard AI, a helpful and friendly assistant."}] + session["history"] + [{"role": "user", "content": user_message}]
            )
            ai_reply = response.choices[0].message.content
        
        # 2. Check if provided key or env key is Hugging Face
        elif is_hf:
            token = provided_key if provided_key.startswith("hf_") else hf_api_token
            ai_reply = generate_hf_response(user_message, session["history"], token)
        
        # 3. Fallback to Mock
        else:
            ai_reply = f"MOCK RESPONSE (v10.0): No valid API key found. Please enter an OpenAI key (sk-...) or Hugging Face token (hf_...) in settings."

        # ... (rest of the history logic)
        session["history"].append({"role": "user", "content": user_message})
        session["history"].append({"role": "assistant", "content": ai_reply})
        if len(session["history"]) > 20: session["history"] = session["history"][-20:]
        session.modified = True

        return jsonify({"reply": ai_reply})

    except Exception as e:
        error_trace = traceback.format_exc()
        print(f"SERVER CRASH: {error_trace}")
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    print("SERVER STARTING: NewChatBot AI (PORT 5012)")
    app.run(debug=False, port=5012)