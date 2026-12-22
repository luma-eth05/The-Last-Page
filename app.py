import json
import os
import uuid

from datetime import date

from groq import Groq
from dotenv import load_dotenv

load_dotenv()

groq_client = Groq(
    api_key=os.getenv("GROQ_API_KEY")
)

from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash
)

import mysql.connector

from werkzeug.security import (
    generate_password_hash, check_password_hash
)

from werkzeug.utils import secure_filename


# ==========================================
# FLASK CONFIGURATION
# ==========================================

app = Flask(
    __name__,
    template_folder=".",
    static_folder=".",
    static_url_path="/assets"
)

app.secret_key = "lastpage_secret_key_change_this"


# ==========================================
# UPLOAD SETTINGS
# ==========================================

UPLOAD_FOLDER = os.path.join(app.root_path, "uploads")

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

MAX_MEMORIES = 50


def allowed_file(filename):

    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


# ==========================================
# DATABASE CONNECTION
# ==========================================

def get_db_connection():

    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="lastpage_db"
    )


# ==========================================
# MEMORY TREE GROWTH SYSTEM
# ==========================================

def get_growth_stage(memory_count):

    if memory_count == 0:
        return "Freshly Planted", "seed"

    elif memory_count <= 5:
        return "Germinating", "sprout"

    elif memory_count <= 12:
        return "Little Sapling", "sapling"

    elif memory_count <= 20:
        return "Growing Tree", "young"

    elif memory_count <= 30:
        return "Growing Strong", "growing"

    elif memory_count <= 40:
        return "Mature Tree", "mature"

    elif memory_count < MAX_MEMORIES:
        return "Almost Fully Grown", "almost"

    return "Fully Grown", "full"


def get_growth_percentage(memory_count):

    return min(
        (memory_count / MAX_MEMORIES) * 100,
        100
    )


# ==========================================
# HOME PAGE
# ==========================================

@app.route("/")
def welcome():

    return render_template("welcome.html")


# ==========================================
# REGISTRATION
# ==========================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        username = request.form["username"].strip()
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if not username:

            flash("Please enter a username!")
            return redirect(url_for("register"))

        if password != confirm_password:

            flash("Passwords do not match!")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)

        db = get_db_connection()
        cursor = db.cursor()

        try:

            cursor.execute(
                """
                INSERT INTO users (username, password)
                VALUES (%s, %s)
                """,
                (username, hashed_password)
            )

            db.commit()

            flash("Account created successfully!")

            return redirect(url_for("login"))

        except mysql.connector.IntegrityError:

            flash("Username already exists!")

        finally:

            cursor.close()
            db.close()

    return render_template("register.html")


# ==========================================
# LOGIN
# ==========================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form["username"].strip()
        password = request.form["password"]

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        try:

            cursor.execute(
                """
                SELECT *
                FROM users
                WHERE username = %s
                """,
                (username,)
            )

            user = cursor.fetchone()

        finally:

            cursor.close()
            db.close()

        if user and check_password_hash(user["password"], password):

            session["user_id"] = user["id"]
            session["username"] = user["username"]

            return redirect(url_for("dashboard"))

        flash("Invalid username or password!")

    return render_template("login.html")


# ==========================================
# DASHBOARD - AI MEMORY CARDS
# ==========================================

@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    # Default content when the user has no memories
    little_joys = "Your little moments of happiness will appear here."
    todays_highlights = "Your today's highlights are waiting to be written."
    random_thoughts = "Your thoughts will find a little home here."

    try:

        # Fetch only this user's saved memories
        journals, garden, capsules = get_user_memories(user_id)

        # Check whether today's journal exists
        today_entry = None

        today_string = date.today().isoformat()

        for journal in journals:

            if journal["entry_date"].isoformat() == today_string:
                today_entry = journal
                break

        # Prepare memory context
        memory_context = f"""
        JOURNAL ENTRIES:
        {journals}

        MEMORY GARDEN:
        {garden}

        OPENED TIME CAPSULES:
        {capsules}
        """

        # Generate today's highlight only when today's entry exists
        if today_entry:

            today_context = f"""
            Today's journal:
            Title: {today_entry['title']}
            Content: {today_entry['content']}
            """

        else:

            today_context = """
            The user has not written a journal entry today.
            Return exactly: No memory saved for today yet.
            """

        # Check whether the user has any memories
        has_memories = bool(journals or garden or capsules)

        if has_memories:

            prompt = f"""
            You are The Keeper, the personal memory companion
            of The Last Page.

            Read the user's actual saved memories and create
            three short dashboard card descriptions.

            CARD 1 - LITTLE JOYS:
            Identify a small happy, beautiful or positive
            moment from the user's saved memories.

            CARD 2 - TODAY'S HIGHLIGHTS:
            {today_context}

            Summarise today's actual journal entry in one
            meaningful sentence.
            If no entry exists today, return:
            No memory saved for today yet.

            CARD 3 - RANDOM THOUGHTS:
            Identify an interesting thought, reflection,
            idea or meaningful detail from the user's memories.

            USER'S SAVED MEMORIES:
            {memory_context}

            IMPORTANT:
            - Use only information found in the memories.
            - Never invent personal experiences.
            - Do not assume the user felt happy unless
              their memories support it.
            - Keep each description short, around 15-25 words.
            - Make the writing warm, natural and meaningful.

            Return ONLY valid JSON in this exact structure:

            {{
                "little_joys": "Short description",
                "todays_highlights": "Short description",
                "random_thoughts": "Short description"
            }}
            """

            completion = groq_client.chat.completions.create(
                model="openai/gpt-oss-120b",
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.5,
                max_completion_tokens=400
            )

            result = completion.choices[0].message.content.strip()

            # Handle possible markdown formatting
            if result.startswith("```"):

                result = result.replace("```json", "")
                result = result.replace("```", "").strip()

            ai_cards = json.loads(result)

            little_joys = ai_cards.get(
                "little_joys",
                little_joys
            )

            todays_highlights = ai_cards.get(
                "todays_highlights",
                todays_highlights
            )

            random_thoughts = ai_cards.get(
                "random_thoughts",
                random_thoughts
            )

    except Exception as e:

        print("DASHBOARD AI ERROR:", e)

    return render_template(
        "dashboard.html",
        little_joys=little_joys,
        todays_highlights=todays_highlights,
        random_thoughts=random_thoughts
    )


# ==========================================
# MEMORY GARDEN
# ==========================================

@app.route("/memory-garden")
def memory_garden():

    if "user_id" not in session:

        return redirect(url_for("login"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        cursor.execute(
            """
            SELECT
                s.id,
                s.seed_name,
                s.created_at,
                COUNT(m.id) AS memory_count

            FROM memory_seeds s

            LEFT JOIN seed_memories m
                ON s.id = m.seed_id

            WHERE s.user_id = %s

            GROUP BY
                s.id,
                s.seed_name,
                s.created_at

            ORDER BY s.created_at ASC
            """,
            (session["user_id"],)
        )

        seeds = cursor.fetchall()

    finally:

        cursor.close()
        db.close()

    for seed in seeds:

        count = seed["memory_count"]

        stage, stage_class = get_growth_stage(count)

        seed["growth_stage"] = stage
        seed["stage_class"] = stage_class
        seed["growth_percentage"] = get_growth_percentage(count)

    return render_template(
        "memory_garden.html",
        seeds=seeds
    )


# ==========================================
# PLANT A NEW MEMORY SEED
# ==========================================

@app.route("/add-plant", methods=["POST"])
def add_plant():

    if "user_id" not in session:

        return redirect(url_for("login"))

    seed_name = request.form.get(
        "seed_name", ""
    ).strip()

    if not seed_name:

        flash("Please give your memory seed a name!")

        return redirect(url_for("memory_garden"))

    db = get_db_connection()
    cursor = db.cursor()

    try:

        cursor.execute(
            """
            INSERT INTO memory_seeds
            (user_id, seed_name)

            VALUES (%s, %s)
            """,
            (session["user_id"], seed_name)
        )

        db.commit()

        flash("Your new memory seed has been planted! 🌱")

    finally:

        cursor.close()
        db.close()

    return redirect(url_for("memory_garden"))


# ==========================================
# OPEN INDIVIDUAL MEMORY TREE
# ==========================================

@app.route("/plant/<int:plant_id>")
def plant_detail(plant_id):

    if "user_id" not in session:

        return redirect(url_for("login"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        cursor.execute(
            """
            SELECT
                id,
                seed_name AS plant_name,
                'Memory Tree' AS plant_type,
                created_at

            FROM memory_seeds

            WHERE id = %s AND user_id = %s
            """,
            (plant_id, session["user_id"])
        )

        plant = cursor.fetchone()

        if not plant:

            flash("Memory tree not found!")

            return redirect(url_for("memory_garden"))

        cursor.execute(
            """
            SELECT *

            FROM seed_memories

            WHERE seed_id = %s
            AND user_id = %s

            ORDER BY created_at DESC
            """,
            (plant_id, session["user_id"])
        )

        memories = cursor.fetchall()

    finally:

        cursor.close()
        db.close()

    count = len(memories)

    stage, level = get_growth_stage(count)

    growth_percentage = get_growth_percentage(count)

    return render_template(
        "plant_detail.html",
        plant=plant,
        memories=memories,
        growth_stage=stage,
        growth_level=level,
        growth_percentage=growth_percentage,
        max_memories=MAX_MEMORIES
    )


# ==========================================
# ADD PHOTO AND QUOTE TO MEMORY TREE
# ==========================================

@app.route("/add-memory/<int:plant_id>", methods=["POST"])
def add_memory(plant_id):

    if "user_id" not in session:

        return redirect(url_for("login"))

    photo = request.files.get("photo")

    quote = request.form.get(
        "quote", ""
    ).strip()

    if not photo or photo.filename == "":

        flash("Please select a photograph!")

        return redirect(
            url_for("plant_detail", plant_id=plant_id)
        )

    if not quote:

        flash("Please add a quote!")

        return redirect(
            url_for("plant_detail", plant_id=plant_id)
        )

    if not allowed_file(photo.filename):

        flash("Only JPG, JPEG, PNG and WEBP images are allowed!")

        return redirect(
            url_for("plant_detail", plant_id=plant_id)
        )

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    filename = None

    try:

        # Verify ownership and lock the seed row
        cursor.execute(
            """
            SELECT id

            FROM memory_seeds

            WHERE id = %s
            AND user_id = %s

            FOR UPDATE
            """,
            (plant_id, session["user_id"])
        )

        seed = cursor.fetchone()

        if not seed:

            db.rollback()

            flash("Memory tree not found!")

            return redirect(url_for("memory_garden"))

        # Check current memory count
        cursor.execute(
            """
            SELECT COUNT(*) AS total

            FROM seed_memories

            WHERE seed_id = %s
            AND user_id = %s
            """,
            (plant_id, session["user_id"])
        )

        count = cursor.fetchone()["total"]

        # Maximum 50 memories per tree
        if count >= MAX_MEMORIES:

            db.rollback()

            flash(
                "This memory tree is fully grown! "
                "Plant a new seed for your next collection."
            )

            return redirect(
                url_for("plant_detail", plant_id=plant_id)
            )

        # Generate a unique filename
        original_name = secure_filename(photo.filename)

        extension = original_name.rsplit(".", 1)[1].lower()

        filename = f"{uuid.uuid4().hex}.{extension}"

        # Save uploaded photograph
        photo_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            filename
        )

        photo.save(photo_path)

        # Save memory in database
        cursor.execute(
            """
            INSERT INTO seed_memories
            (seed_id, user_id, photo, quote)

            VALUES (%s, %s, %s, %s)
            """,
            (
                plant_id,
                session["user_id"],
                filename,
                quote
            )
        )

        db.commit()

        flash("Your memory has been saved. Your tree is growing! 🌱")

    except Exception:

        db.rollback()

        # Remove uploaded file if database insertion fails
        if filename:

            photo_path = os.path.join(
                app.config["UPLOAD_FOLDER"],
                filename
            )

            if os.path.exists(photo_path):
                os.remove(photo_path)

        raise

    finally:

        cursor.close()
        db.close()

    return redirect(
        url_for("plant_detail", plant_id=plant_id)
    )


# ==========================================
# REMOVE A SAVED MEMORY
# ==========================================

@app.route("/delete-memory/<int:memory_id>", methods=["POST"])
def delete_memory(memory_id):

    if "user_id" not in session:

        return redirect(url_for("login"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:

        cursor.execute(
            """
            SELECT id, seed_id, photo

            FROM seed_memories

            WHERE id = %s
            AND user_id = %s
            """,
            (memory_id, session["user_id"])
        )

        memory = cursor.fetchone()

        if not memory:

            flash("Memory not found!")

            return redirect(url_for("memory_garden"))

        seed_id = memory["seed_id"]
        photo_filename = memory["photo"]

        cursor.execute(
            """
            DELETE FROM seed_memories

            WHERE id = %s
            AND user_id = %s
            """,
            (memory_id, session["user_id"])
        )

        db.commit()

        # Delete the associated photograph
        photo_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            photo_filename
        )

        if os.path.exists(photo_path):

            os.remove(photo_path)

        flash("Memory removed successfully.")

    finally:

        cursor.close()
        db.close()

    return redirect(
        url_for("plant_detail", plant_id=seed_id)
    )

# ==========================================
# REMOVE MEMORY SEED AND ALL ITS MEMORIES
# ==========================================

@app.route("/delete-plant/<int:plant_id>", methods=["POST"])
def delete_plant(plant_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    photo_files = []

    try:

        # Verify seed ownership
        cursor.execute(
            """
            SELECT id
            FROM memory_seeds
            WHERE id = %s AND user_id = %s
            """,
            (plant_id, session["user_id"])
        )

        seed = cursor.fetchone()

        if not seed:
            flash("Memory seed not found!")
            return redirect(url_for("memory_garden"))

        # Get all photographs belonging to this seed
        cursor.execute(
            """
            SELECT photo
            FROM seed_memories
            WHERE seed_id = %s AND user_id = %s
            """,
            (plant_id, session["user_id"])
        )

        memories = cursor.fetchall()

        photo_files = [
            memory["photo"] for memory in memories
        ]

        # Delete all memories belonging to this seed
        cursor.execute(
            """
            DELETE FROM seed_memories
            WHERE seed_id = %s AND user_id = %s
            """,
            (plant_id, session["user_id"])
        )

        # Delete the seed itself
        cursor.execute(
            """
            DELETE FROM memory_seeds
            WHERE id = %s AND user_id = %s
            """,
            (plant_id, session["user_id"])
        )

        db.commit()

        # Delete associated photograph files
        for filename in photo_files:

            photo_path = os.path.join(
                app.config["UPLOAD_FOLDER"],
                filename
            )

            if os.path.exists(photo_path):
                os.remove(photo_path)

        flash("Memory seed and its collection removed successfully.")

    except Exception:

        db.rollback()
        raise

    finally:

        cursor.close()
        db.close()

    return redirect(url_for("memory_garden"))

# ==========================================
# BOOK OF MEMORIES - TODAY'S PAGE
# ==========================================

# ==========================================
# BOOK OF MEMORIES - DAILY JOURNAL
# ==========================================

@app.route("/today-page", methods=["GET", "POST"])
def today_page():

    if "user_id" not in session:
        return redirect(url_for("login"))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    user_id = session["user_id"]

    try:

        if request.method == "POST":

            selected_date = request.form.get("entry_date")
            title = request.form.get("title", "").strip()
            content = request.form.get("content", "").strip()
            photo = request.files.get("photo")

            try:
                selected_date = date.fromisoformat(selected_date)
            except (ValueError, TypeError):
                flash("Invalid date selected!")
                return redirect(url_for("today_page"))

            if not title or not content:
                flash("Please write a title and your memories!")
                return redirect(
                    url_for("today_page", date=selected_date.isoformat())
                )

            filename = None

            if photo and photo.filename:

                if not allowed_file(photo.filename):
                    flash("Invalid photograph format!")
                    return redirect(
                        url_for("today_page", date=selected_date.isoformat())
                    )

                extension = secure_filename(photo.filename).rsplit(".", 1)[1].lower()

                filename = f"{uuid.uuid4().hex}.{extension}"

                photo.save(
                    os.path.join(
                        app.config["UPLOAD_FOLDER"],
                        filename
                    )
                )

            try:

                cursor.execute(
                    """
                    SELECT id, photo
                    FROM daily_memories
                    WHERE user_id = %s AND entry_date = %s
                    """,
                    (user_id, selected_date)
                )

                existing = cursor.fetchone()

                if existing:

                    old_photo = existing["photo"]

                    if filename:
                        cursor.execute(
                            """
                            UPDATE daily_memories
                            SET title=%s, content=%s, photo=%s
                            WHERE id=%s
                            """,
                            (title, content, filename, existing["id"])
                        )
                    else:
                        cursor.execute(
                            """
                            UPDATE daily_memories
                            SET title=%s, content=%s
                            WHERE id=%s
                            """,
                            (title, content, existing["id"])
                        )

                else:

                    old_photo = None

                    cursor.execute(
                        """
                        INSERT INTO daily_memories
                        (user_id, entry_date, title, content, photo)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        (user_id, selected_date, title, content, filename)
                    )

                db.commit()

                if filename and old_photo:

                    old_path = os.path.join(
                        app.config["UPLOAD_FOLDER"],
                        old_photo
                    )

                    if os.path.exists(old_path):
                        os.remove(old_path)

                flash("Your memory has been saved! 🌙")

            except Exception:

                db.rollback()

                if filename:
                    new_path = os.path.join(
                        app.config["UPLOAD_FOLDER"],
                        filename
                    )

                    if os.path.exists(new_path):
                        os.remove(new_path)

                raise

            return redirect(
                url_for("today_page", date=selected_date.isoformat())
            )

        # Selected date
        selected_date = request.args.get(
            "date",
            date.today().isoformat()
        )

        try:
            selected_date = date.fromisoformat(selected_date)
        except ValueError:
            selected_date = date.today()

        # Load selected day's memory
        cursor.execute(
            """
            SELECT *
            FROM daily_memories
            WHERE user_id = %s AND entry_date = %s
            """,
            (user_id, selected_date)
        )

        entry = cursor.fetchone()

        # Load all dates containing saved memories
        cursor.execute(
            """
            SELECT entry_date
            FROM daily_memories
            WHERE user_id = %s
            """,
            (user_id,)
        )

        saved_dates = [
            row["entry_date"].isoformat()
            for row in cursor.fetchall()
        ]

    finally:

        cursor.close()
        db.close()

    return render_template(
        "today_page.html",
        entry=entry,
        selected_date=selected_date.isoformat(),
        saved_dates=saved_dates
    )

@app.route('/delete-today-memory', methods=['POST'])
def delete_today_memory():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']
    entry_date = request.form.get('entry_date')

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT id, photo
            FROM daily_memories
            WHERE user_id = %s AND entry_date = %s
        """, (user_id, entry_date))

        entry = cursor.fetchone()

        if entry:

            # Delete database record
            cursor.execute("""
                DELETE FROM daily_memories
                WHERE user_id = %s AND entry_date = %s
            """, (user_id, entry_date))

            conn.commit()

            # Delete associated photograph
            if entry['photo']:

                photo_path = os.path.join(
                    app.config['UPLOAD_FOLDER'],
                    entry['photo']
                )

                if os.path.isfile(photo_path):
                    os.remove(photo_path)

            flash("Your memory has been deleted.")

        else:

            flash("Memory not found.")

    except Exception as e:

        conn.rollback()
        print("Delete error:", e)
        flash("Unable to delete this memory.")

    finally:

        cursor.close()
        conn.close()

    return redirect(
        url_for('today_page', date=entry_date)
    )

# ==============================
# TIME CAPSULE
# ==============================

@app.route("/time-capsule", methods=["GET", "POST"])
def time_capsule():

    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="lastpage_db"
    )

    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        message = request.form.get("message", "").strip()
        open_date = request.form.get("open_date", "")

        if not title or not message or not open_date:
            flash("Please fill in all the details.")
        else:
            try:
                selected_date = date.fromisoformat(open_date)

                if selected_date <= date.today():
                    flash("Choose a future date to open your capsule.")
                else:
                    cursor.execute("""
                        INSERT INTO time_capsules
                        (user_id, title, message, open_date)
                        VALUES (%s, %s, %s, %s)
                    """, (user_id, title, message, selected_date))

                    conn.commit()
                    flash("Your time capsule has been sealed! 🌙")

            except ValueError:
                flash("Please select a valid date.")

        cursor.close()
        conn.close()

        return redirect(url_for("time_capsule"))

    cursor.execute("""
        SELECT *
        FROM time_capsules
        WHERE user_id = %s
        ORDER BY created_at DESC
    """, (user_id,))

    capsules = cursor.fetchall()

    today = date.today()

    for capsule in capsules:
        capsule["is_open"] = capsule["open_date"] <= today

    cursor.close()
    conn.close()

    return render_template(
        "time_capsule.html",
        capsules=capsules,
        today=today.isoformat()
    )


# ==============================
# DELETE TIME CAPSULE
# ==============================

@app.route("/delete-capsule/<int:capsule_id>", methods=["POST"])
def delete_capsule(capsule_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="lastpage_db"
    )

    cursor = conn.cursor()

    cursor.execute("""
        DELETE FROM time_capsules
        WHERE id = %s AND user_id = %s
    """, (capsule_id, session["user_id"]))

    conn.commit()

    cursor.close()
    conn.close()

    flash("Time capsule deleted.")

    return redirect(url_for("time_capsule"))

# ==========================================
# THE KEEPER - AI MEMORY COMPANION
# ==========================================

@app.route("/keeper")
def keeper():

    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="lastpage_db"
    )

    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT id, title, created_at
        FROM ai_conversations
        WHERE user_id = %s
        ORDER BY created_at DESC
    """, (user_id,))

    conversations = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        "keeper.html",
        conversations=conversations
    )


# ==========================================
# FETCH USER MEMORIES
# ==========================================

def get_user_memories(user_id):

    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="lastpage_db"
    )

    cursor = conn.cursor(dictionary=True)

    # JOURNAL MEMORIES

    cursor.execute("""
        SELECT entry_date, title, content
        FROM daily_memories
        WHERE user_id = %s
        ORDER BY entry_date DESC
        LIMIT 15
    """, (user_id,))

    journals = cursor.fetchall()

    # GARDEN MEMORIES

    cursor.execute("""
        SELECT
            s.seed_name,
            m.quote,
            m.created_at
        FROM memory_seeds s
        JOIN seed_memories m
            ON s.id = m.seed_id
        WHERE s.user_id = %s
          AND m.user_id = %s
        ORDER BY m.created_at DESC
        LIMIT 15
    """, (user_id, user_id))

    garden = cursor.fetchall()

    # ONLY OPENED TIME CAPSULES

    cursor.execute("""
        SELECT title, message, open_date
        FROM time_capsules
        WHERE user_id = %s
          AND open_date <= CURDATE()
        ORDER BY open_date DESC
        LIMIT 10
    """, (user_id,))

    capsules = cursor.fetchall()

    cursor.close()
    conn.close()

    return journals, garden, capsules


# ==========================================
# AI CHAT
# ==========================================

@app.route("/keeper/chat", methods=["POST"])
def keeper_chat():

    if "user_id" not in session:
        return {"error": "Please log in again."}, 401

    user_id = session["user_id"]

    data = request.get_json(silent=True) or {}

    user_message = data.get("message", "").strip()
    conversation_id = data.get("conversation_id")

    if not user_message:
        return {"error": "Please enter a message."}, 400

    if len(user_message) > 3000:
        return {"error": "Message is too long."}, 400

    conn = mysql.connector.connect(
        host="localhost",
        user="root",
        password="",
        database="lastpage_db"
    )

    cursor = conn.cursor(dictionary=True)

    try:

        # CREATE OR CHECK CONVERSATION

        if conversation_id:

            cursor.execute("""
                SELECT id
                FROM ai_conversations
                WHERE id = %s AND user_id = %s
            """, (conversation_id, user_id))

            conversation = cursor.fetchone()

            if not conversation:
                return {"error": "Conversation not found."}, 404

        else:

            cursor.execute("""
                INSERT INTO ai_conversations
                (user_id, title)
                VALUES (%s, %s)
            """, (user_id, user_message[:45]))

            conversation_id = cursor.lastrowid
            conn.commit()

        # SAVE USER MESSAGE

        cursor.execute("""
            INSERT INTO ai_messages
            (conversation_id, user_id, role, message)
            VALUES (%s, %s, 'user', %s)
        """, (conversation_id, user_id, user_message))

        conn.commit()

        # LOAD RECENT CHAT HISTORY

        cursor.execute("""
            SELECT role, message
            FROM ai_messages
            WHERE conversation_id = %s
              AND user_id = %s
            ORDER BY created_at DESC, id DESC
            LIMIT 12
        """, (conversation_id, user_id))

        history = list(reversed(cursor.fetchall()))

        # LOAD PERSONAL MEMORIES

        journals, garden, capsules = get_user_memories(user_id)

        memory_context = f"""
        JOURNAL ENTRIES:
        {journals}

        MEMORY GARDEN:
        {garden}

        OPENED TIME CAPSULES:
        {capsules}
        """

        system_prompt = f"""
        You are The Keeper, the personal memory companion
        inside an application called The Last Page.

        Your personality:
        - Warm, thoughtful and gentle.
        - Friendly and natural.
        - Supportive without being overly dramatic.
        - Speak like a caring companion.

        Your responsibilities:
        - Talk about the user's daily experiences.
        - Help them reflect on friendships and emotions.
        - Recall their saved memories when relevant.
        - Help them understand their personal journey.

        IMPORTANT MEMORY RULES:

        1. Use the supplied personal memories as your source
           when discussing the user's past.

        2. Never invent personal experiences, relationships
           or events.

        3. If you cannot find a memory, honestly say that
           you don't have that information.

        4. Clearly distinguish saved memories from
           imagination or fictional stories.

        5. Never claim that you remember something that
           is not present in the supplied context.

        6. Never reveal another user's information.

        USER'S SAVED MEMORIES:
        {memory_context}
        """

        messages = [
            {
                "role": "system",
                "content": system_prompt
            }
        ]

        messages.extend([
            {
                "role": item["role"],
                "content": item["message"]
            }
            for item in history
        ])

        # GROQ RESPONSE
        completion = groq_client.chat.completions.create(
    model="openai/gpt-oss-120b",
    messages=messages,
    temperature=0.7,
    max_completion_tokens=700
)

        

        ai_reply = completion.choices[0].message.content

        # SAVE AI RESPONSE

        cursor.execute("""
            INSERT INTO ai_messages
            (conversation_id, user_id, role, message)
            VALUES (%s, %s, 'assistant', %s)
        """, (conversation_id, user_id, ai_reply))

        conn.commit()

        return {
            "reply": ai_reply,
            "conversation_id": conversation_id
        }

    except Exception as e:

        print("KEEPER ERROR:", e)

        conn.rollback()

        return {
            "error": "The Keeper couldn't respond right now. Please try again."
        }, 500

    finally:

        cursor.close()
        conn.close()

# ==========================================
# LOAD PREVIOUS KEEPER CONVERSATION
# ==========================================

@app.route("/keeper/conversation/<int:conversation_id>")
def load_keeper_conversation(conversation_id):

    if "user_id" not in session:
        return {"error": "Please log in again."}, 401

    user_id = session["user_id"]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:

        # Check whether this conversation belongs to the user
        cursor.execute("""
            SELECT id
            FROM ai_conversations
            WHERE id = %s AND user_id = %s
        """, (conversation_id, user_id))

        conversation = cursor.fetchone()

        if not conversation:
            return {"error": "Conversation not found."}, 404

        # Fetch all messages from this conversation
        cursor.execute("""
            SELECT role, message
            FROM ai_messages
            WHERE conversation_id = %s
              AND user_id = %s
            ORDER BY created_at ASC, id ASC
        """, (conversation_id, user_id))

        messages = cursor.fetchall()

        return {
            "messages": messages
        }

    except Exception as e:

        print("LOAD CONVERSATION ERROR:", e)

        return {
            "error": "Unable to load conversation."
        }, 500

    finally:

        cursor.close()
        conn.close()

@app.route("/keeper/delete-conversation/<int:conversation_id>", methods=["POST"])
def delete_keeper_conversation(conversation_id):

    if "user_id" not in session:
        return {"error": "Please log in again."}, 401

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Verify conversation ownership
        cursor.execute("""
            SELECT id
            FROM ai_conversations
            WHERE id = %s AND user_id = %s
        """, (conversation_id, session["user_id"]))

        conversation = cursor.fetchone()

        if not conversation:
            return {"error": "Conversation not found."}, 404

        # Delete its messages first
        cursor.execute("""
            DELETE FROM ai_messages
            WHERE conversation_id = %s AND user_id = %s
        """, (conversation_id, session["user_id"]))

        # Delete conversation
        cursor.execute("""
            DELETE FROM ai_conversations
            WHERE id = %s AND user_id = %s
        """, (conversation_id, session["user_id"]))

        conn.commit()

        return {
            "success": True,
            "message": "Conversation deleted."
        }

    except Exception as e:
        conn.rollback()
        print("Delete conversation error:", e)

        return {"error": "Unable to delete conversation."}, 500

    finally:
        cursor.close()
        conn.close()

# ==========================================
# THE KEEPER - CREATE A STORY
# ==========================================

@app.route("/keeper/story")
def keeper_story():

    if "user_id" not in session:
        return redirect(url_for("login"))

    user_id = session["user_id"]

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT id, title, created_at
            FROM keeper_stories
            WHERE user_id = %s
            ORDER BY created_at DESC
        """, (user_id,))

        stories = cursor.fetchall()

    finally:

        cursor.close()
        conn.close()

    return render_template(
        "story.html",
        stories=stories
    )


# ==========================================
# GENERATE STORY
# ==========================================

@app.route("/keeper/story/generate", methods=["POST"])
def generate_keeper_story():

    if "user_id" not in session:
        return {"error": "Please log in again."}, 401

    data = request.get_json(silent=True) or {}

    idea = data.get("idea", "").strip()
    story_type = data.get("story_type", "memory").strip()

    if len(idea) > 1000:
        return {"error": "Your story idea is too long."}, 400

    if story_type not in ("memory", "custom"):
        return {"error": "Invalid story type."}, 400

    try:

        journals, garden, capsules = get_user_memories(
            session["user_id"]
        )

        memory_context = f"""
        JOURNAL ENTRIES:
        {journals}

        MEMORY GARDEN:
        {garden}

        OPENED TIME CAPSULES:
        {capsules}
        """

        if story_type == "memory":

            instruction = """
            Create a beautiful, imaginative fictional story
            inspired by the user's saved memories.

            Use the memories as inspiration.
            Do not present fictional events as real events.
            If there are no memories, create a gentle
            imaginative story without inventing personal facts.
            """

        else:

            if not idea:
                return {"error": "Please enter a story idea."}, 400

            instruction = f"""
            Write a creative and engaging fictional story
            based on this idea:

            {idea}

            You may use the user's memories for gentle
            inspiration, but do not invent personal facts.
            """

        messages = [

            {
                "role": "system",
                "content": """
                You are The Keeper, a creative storyteller
                inside The Last Page.

                Write dreamy, emotional and engaging stories.

                Use beautiful descriptions and natural dialogue.
                Give every story a suitable title.

                Return the story in this format:

                TITLE: [Story title]

                [Complete story]

                Clearly keep fictional events separate
                from the user's real memories.
                """
            },

            {
                "role": "user",
                "content": f"""
                {instruction}

                USER'S SAVED MEMORIES:

                {memory_context}
                """
            }

        ]

        completion = groq_client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=messages,
            temperature=0.8,
            max_completion_tokens=1800
        )

        generated_text = completion.choices[0].message.content.strip()

        if generated_text.startswith("TITLE:"):

            parts = generated_text.split("\n", 1)

            title = parts[0].replace("TITLE:", "").strip()

            content = parts[1].strip() if len(parts) > 1 else ""

        else:

            title = "A Story from The Keeper"
            content = generated_text

        return {
            "success": True,
            "title": title,
            "content": content
        }

    except Exception as e:

        print("STORY GENERATION ERROR:", e)

        return {
            "error": "The Keeper couldn't create your story right now."
        }, 500


# ==========================================
# SAVE STORY
# ==========================================

@app.route("/keeper/story/save", methods=["POST"])
def save_keeper_story():

    if "user_id" not in session:
        return {"error": "Please log in again."}, 401

    data = request.get_json(silent=True) or {}

    title = data.get("title", "").strip()
    content = data.get("content", "").strip()

    if not title or not content:
        return {"error": "Story details are missing."}, 400

    if len(title) > 255:
        return {"error": "Story title is too long."}, 400

    conn = get_db_connection()
    cursor = conn.cursor()

    try:

        cursor.execute("""
            INSERT INTO keeper_stories
            (user_id, title, content)
            VALUES (%s, %s, %s)
        """, (
            session["user_id"],
            title,
            content
        ))

        story_id = cursor.lastrowid

        conn.commit()

        return {
            "success": True,
            "story_id": story_id,
            "message": "Your story has been saved."
        }

    except Exception as e:

        conn.rollback()

        print("STORY SAVE ERROR:", e)

        return {"error": "Unable to save your story."}, 500

    finally:

        cursor.close()
        conn.close()


# ==========================================
# OPEN PREVIOUS STORY
# ==========================================

@app.route("/keeper/story/<int:story_id>")
def open_keeper_story(story_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT id, title, content, created_at
            FROM keeper_stories
            WHERE id = %s AND user_id = %s
        """, (
            story_id,
            session["user_id"]
        ))

        story = cursor.fetchone()

        if not story:
            flash("Story not found.")
            return redirect(url_for("keeper_story"))

    finally:

        cursor.close()
        conn.close()

    return render_template(
        "story.html",
        stories=[],
        selected_story=story
    )


# ==========================================
# DELETE SAVED STORY
# ==========================================

@app.route("/keeper/story/delete/<int:story_id>", methods=["POST"])
def delete_keeper_story(story_id):

    if "user_id" not in session:
        return {"error": "Please log in again."}, 401

    conn = get_db_connection()
    cursor = conn.cursor()

    try:

        cursor.execute("""
            DELETE FROM keeper_stories
            WHERE id = %s AND user_id = %s
        """, (
            story_id,
            session["user_id"]
        ))

        conn.commit()

        if cursor.rowcount == 0:
            return {"error": "Story not found."}, 404

        return {
            "success": True,
            "message": "Story deleted."
        }

    except Exception as e:

        conn.rollback()

        print("STORY DELETE ERROR:", e)

        return {"error": "Unable to delete story."}, 500

    finally:

        cursor.close()
        conn.close()

        # ==========================================
# THE KEEPER - POEM PAGE
# ==========================================

@app.route("/keeper/poem")
def keeper_poem():

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT id, title, created_at
        FROM keeper_poems
        WHERE user_id = %s
        ORDER BY created_at DESC
    """, (session["user_id"],))

    poems = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("poem.html", poems=poems)


# ==========================================
# GENERATE POEM
# ==========================================

@app.route("/keeper/poem/generate", methods=["POST"])
def generate_keeper_poem():

    if "user_id" not in session:
        return {"success": False, "error": "Please log in again."}, 401

    data = request.get_json() or {}

    poem_type = data.get("poem_type", "memory")
    idea = data.get("idea", "").strip()

    if poem_type not in ["memory", "custom"]:
        return {"success": False, "error": "Invalid poem type."}, 400

    if poem_type == "custom" and not idea:
        return {"success": False, "error": "Please enter your poem idea."}, 400

    try:

        memories = get_user_memories(session["user_id"])

        prompt = f"""
        You are The Keeper, a gentle and imaginative poetry writer.

        Write a beautiful, emotional and dreamy poem.

        User's saved memories:
        {memories}

        User's idea:
        {idea if poem_type == "custom" else "Use the saved memories as inspiration."}

        Instructions:
        - Give the poem a beautiful title.
        - Write the title in this format: TITLE: Your Title
        - Write the poem below the title.
        - Use beautiful imagery and emotional language.
        - Make the poem meaningful and original.
        - Do not invent real personal memories.
        - Fictional imagery is allowed.
        """

        response = groq_client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.8,
            max_completion_tokens=1500
        )

        result = response.choices[0].message.content.strip()

        if result.startswith("TITLE:"):

            lines = result.split("\n", 1)

            title = lines[0].replace("TITLE:", "").strip()

            content = lines[1].strip() if len(lines) > 1 else ""

        else:

            title = "A Little Piece of Poetry"
            content = result

        return {
            "success": True,
            "title": title,
            "content": content
        }

    except Exception as e:

        print("POEM GENERATION ERROR:", e)

        return {
            "success": False,
            "error": "Something went wrong while creating your poem."
        }, 500


# ==========================================
# SAVE POEM
# ==========================================

@app.route("/keeper/poem/save", methods=["POST"])
def save_keeper_poem():

    if "user_id" not in session:
        return {"success": False, "error": "Please log in again."}, 401

    data = request.get_json() or {}

    title = data.get("title", "").strip()
    content = data.get("content", "").strip()

    if not title or not content:
        return {
            "success": False,
            "error": "Poem title and content are required."
        }, 400

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO keeper_poems (user_id, title, content)
        VALUES (%s, %s, %s)
    """, (session["user_id"], title, content))

    poem_id = cursor.lastrowid

    conn.commit()

    cursor.close()
    conn.close()

    return {
        "success": True,
        "poem_id": poem_id
    }


# ==========================================
# OPEN SAVED POEM
# ==========================================

@app.route("/keeper/poem/<int:poem_id>")
def open_keeper_poem(poem_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT id, title, content, created_at
        FROM keeper_poems
        WHERE id = %s AND user_id = %s
    """, (poem_id, session["user_id"]))

    poem = cursor.fetchone()

    cursor.close()
    conn.close()

    if not poem:
        return redirect(url_for("keeper_poem"))

    return render_template(
        "poem.html",
        poems=[],
        selected_poem=poem
    )


# ==========================================
# DELETE SAVED POEM
# ==========================================

@app.route("/keeper/poem/delete/<int:poem_id>", methods=["POST"])
def delete_keeper_poem(poem_id):

    if "user_id" not in session:
        return {"success": False, "error": "Please log in again."}, 401

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        DELETE FROM keeper_poems
        WHERE id = %s AND user_id = %s
    """, (poem_id, session["user_id"]))

    conn.commit()

    deleted = cursor.rowcount

    cursor.close()
    conn.close()

    if deleted == 0:
        return {"success": False, "error": "Poem not found."}, 404

    return {"success": True}


# ==========================================
# LOGOUT
# ==========================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


# ==========================================
# FILE SIZE ERROR
# ==========================================

@app.errorhandler(413)
def file_too_large(error):

    flash("Image is too large! Maximum upload size is 5 MB.")

    return redirect(url_for("memory_garden"))


# ==========================================
# RUN APPLICATION
# ==========================================

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True
    )
