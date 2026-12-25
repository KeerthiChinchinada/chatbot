from flask import Flask, render_template, request, jsonify, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
from database import db, User, Conversation, Message
from rag import process_pdf, ask_question
import os

app = Flask(__name__)
app.secret_key = "office_assistant_secret"

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///office.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = "uploads"

db.init_app(app)

os.makedirs("uploads", exist_ok=True)

with app.app_context():
    db.create_all()


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/register", methods=["POST"])
def register():
    username = request.form["username"]
    password = request.form["password"]

    if User.query.filter_by(username=username).first():
        return jsonify({"error": "Account already exists"})

    user = User(
        username=username,
        password=generate_password_hash(password)
    )
    db.session.add(user)
    db.session.commit()

    return jsonify({"message": "Account created successfully"})


@app.route("/login", methods=["POST"])
def login():
    username = request.form["username"]
    password = request.form["password"]

    user = User.query.filter_by(username=username).first()

    if user and check_password_hash(user.password, password):
        session["user_id"] = user.id
        session["username"] = user.username
        return jsonify({"message": "Login successful"})

    return jsonify({"error": "Invalid username or password"})


@app.route("/upload", methods=["POST"])
def upload():
    if "user_id" not in session:
        return jsonify({"error": "Please login first"})

    file = request.files.get("file")

    if not file or not file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Please select a PDF file"})

    path = os.path.join(app.config["UPLOAD_FOLDER"], file.filename)
    file.save(path)

    result = process_pdf(path)
    return jsonify({"message": result})


@app.route("/chat", methods=["POST"])
def chat():
    if "user_id" not in session:
        return jsonify({"error": "Please login first"})

    question = request.json.get("question", "").strip()

    if not question:
        return jsonify({"error": "Enter a question"})

    answer = ask_question(question)

    conversation = Conversation.query.filter_by(
        user_id=session["user_id"]
    ).order_by(Conversation.id.desc()).first()

    if not conversation:
        conversation = Conversation(
            user_id=session["user_id"],
            title=question[:50]
        )
        db.session.add(conversation)
        db.session.commit()

    db.session.add(Message(
        conversation_id=conversation.id,
        role="user",
        content=question
    ))

    db.session.add(Message(
        conversation_id=conversation.id,
        role="assistant",
        content=answer
    ))

    db.session.commit()

    return jsonify({"answer": answer})


@app.route("/history")
def history():
    if "user_id" not in session:
        return jsonify({"error": "Please login first"})

    conversations = Conversation.query.filter_by(
        user_id=session["user_id"]
    ).all()

    result = []
    for conversation in conversations:
        messages = Message.query.filter_by(
            conversation_id=conversation.id
        ).all()

        result.append({
            "title": conversation.title,
            "messages": [
                {"role": m.role, "content": m.content}
                for m in messages
            ]
        })

    return jsonify(result)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


if __name__ == "__main__":
    app.run(debug=True)