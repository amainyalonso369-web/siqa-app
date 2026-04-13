from flask import Flask, render_template, request, redirect, url_for, session
import json
import random
import os

app = Flask(__name__)
app.secret_key = "secret123"

def load_questions():
    data = {}
    for level in ["facile", "moyen", "difficile"]:
        path = f"data/{level}.json"
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data[level] = json.load(f)
        else:
            data[level] = []
    return data

QUESTIONS = load_questions()

@app.route('/')
def home():
    return render_template('home.html')

@app.route('/start')
def start():
    session.clear()
    session['score'] = 0
    session['level'] = "facile"
    session['index'] = 0
    session['max'] = 15
    # Use lists instead of sets - Flask can serialize lists to JSON
    session['used'] = {"facile": [], "moyen": [], "difficile": []}
    session['history'] = []
    session['answers'] = {}
    session.modified = True
    return redirect('/question')

@app.route('/question')
def question():
    index = session.get('index', 0)
    max_questions = session.get('max', 15)
    
    # If we've completed all questions, go to result
    if index >= max_questions:
        return redirect('/result')

    # Check if question already exists in history
    if index < len(session.get('history', [])):
        q = session['history'][index]
    else:
        # Generate a new question
        level = session.get('level', 'facile')
        questions = QUESTIONS.get(level, [])
        used_ids = session.get('used', {}).get(level, [])
        
        # Find available questions (not in used_ids list)
        available = [x for x in questions if x['id'] not in used_ids]

        # If no questions available at this level, return result
        if not available:
            return redirect('/result')

        # Select a random question
        new_q = random.choice(available)

        # Shuffle options and find correct answer
        options = new_q['options'][:]
        correct_text = options[new_q['answer']]
        random.shuffle(options)
        correct_index = options.index(correct_text)

        # Create question object
        q = {
            "id": new_q['id'],
            "question": new_q['question'],
            "options": options,
            "correct": correct_index,
            "level": level
        }

        # Store in history and mark as used
        session['history'].append(q)
        if 'used' not in session:
            session['used'] = {"facile": [], "moyen": [], "difficile": []}
        
        # Add to used list (lists are JSON-serializable)
        if new_q['id'] not in session['used'][level]:
            session['used'][level].append(new_q['id'])
        
        session.modified = True

    # Get saved answer if exists
    saved_answer = session.get('answers', {}).get(str(index))

    return render_template(
        'question.html',
        question=q,
        level=q['level'].upper(),
        question_number=index + 1,
        total=session.get('max', 15),
        saved_answer=saved_answer
    )

@app.route('/answer', methods=['POST'])
def answer():
    try:
        selected = request.form.get('answer')
        
        # Handle no answer selected
        if selected is None:
            selected = -1
        else:
            selected = int(selected)

        index = session.get('index', 0)
        history = session.get('history', [])
        
        # Safety check
        if index >= len(history):
            return redirect('/question')
        
        q = history[index]

        # Store the answer
        session['answers'][str(index)] = selected

        # Check if this is the first time answering this question
        key = "checked_" + str(index)
        if key not in session:
            # First time answering - evaluate and adapt level
            if selected == q['correct']:
                # Correct answer - increase difficulty
                session['score'] = session.get('score', 0) + 1
                current_level = q['level']
                
                if current_level == "facile":
                    session['level'] = "moyen"
                elif current_level == "moyen":
                    session['level'] = "difficile"
                # difficile stays difficile
            else:
                # Wrong answer - decrease difficulty
                current_level = q['level']
                
                if current_level == "difficile":
                    session['level'] = "moyen"
                elif current_level == "moyen":
                    session['level'] = "facile"
                # facile stays facile
            
            session[key] = True

        session['index'] = index + 1
        session.modified = True
        return redirect('/question')
    
    except Exception as e:
        print(f"Error in /answer: {e}")
        return redirect('/question')

@app.route('/next')
def next_q():
    index = session.get('index', 0)
    history = session.get('history', [])
    max_questions = session.get('max', 15)
    
    # Only go to next if question exists in history (already answered)
    if index < len(history) - 1 and index < max_questions - 1:
        session['index'] += 1
        session.modified = True
    
    return redirect('/question')

@app.route('/previous')
def prev_q():
    index = session.get('index', 0)
    
    # Only go back if there's a previous question
    if index > 0:
        session['index'] -= 1
        session.modified = True
    
    return redirect('/question')

@app.route('/result')
def result():
    score = session.get('score', 0)
    total = session.get('max', 15)
    percent = int((score / total) * 100) if total > 0 else 0

    # Determine final level
    if percent >= 80:
        level = "Expert"
    elif percent >= 60:
        level = "Avancé"
    elif percent >= 40:
        level = "Intermédiaire"
    else:
        level = "Débutant"

    return render_template(
        'result.html',
        score=score,
        total=total,
        percentage=percent,
        final_level=level,
        history=session.get('history', []),
        answers=session.get('answers', {})
    )

# ADMIN ROUTES
@app.route('/admin')
def admin():
    return render_template('admin.html', QUESTIONS=QUESTIONS)

@app.route('/admin/add', methods=['POST'])
def admin_add():
    try:
        level = request.form.get('level')
        question_text = request.form.get('question')
        option1 = request.form.get('option1')
        option2 = request.form.get('option2')
        option3 = request.form.get('option3')
        option4 = request.form.get('option4')
        correct = int(request.form.get('correct')) - 1

        # Find max ID for this level
        max_id = max([q['id'] for q in QUESTIONS[level]], default=0)
        
        new_question = {
            "id": max_id + 1,
            "question": question_text,
            "options": [option1, option2, option3, option4],
            "answer": correct
        }

        QUESTIONS[level].append(new_question)

        # Save to file
        with open(f"data/{level}.json", "w", encoding="utf-8") as f:
            json.dump(QUESTIONS[level], f, ensure_ascii=False, indent=2)

        return redirect('/admin')
    except Exception as e:
        print(f"Error in admin_add: {e}")
        return redirect('/admin')

@app.route('/admin/delete/<level>/<int:qid>')
def admin_delete(level, qid):
    try:
        QUESTIONS[level] = [q for q in QUESTIONS[level] if q['id'] != qid]
        with open(f"data/{level}.json", "w", encoding="utf-8") as f:
            json.dump(QUESTIONS[level], f, ensure_ascii=False, indent=2)
        return redirect('/admin')
    except Exception as e:
        print(f"Error in admin_delete: {e}")
        return redirect('/admin')

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)