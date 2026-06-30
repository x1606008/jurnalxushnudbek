from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from werkzeug.security import check_password_hash, generate_password_hash
from functools import wraps
from datetime import datetime
import os
import database

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'jurnal-secret-key-2026')

# Initialize database on startup
database.init_db()

@app.context_processor
def utility_processor():
    return {'now': datetime.now}

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def teacher_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session or session.get('role') not in ('teacher', 'admin'):
            flash("Faqat o'qituvchilar uchun", 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

@app.route('/')
def index():
    if 'user_id' in session:
        if session['role'] == 'teacher':
            return redirect(url_for('teacher_dashboard'))
        elif session['role'] == 'student':
            return redirect(url_for('student_dashboard'))
        elif session['role'] == 'admin':
            return redirect(url_for('manage_students'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        db = database.get_db()
        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['full_name'] = user['full_name']
            session['role'] = user['role']
            flash(f"Xush kelibsiz, {user['full_name']}!", 'success')
            return redirect(url_for('index'))
        flash("Login yoki parol noto'g'ri", 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ==================== TEACHER ROUTES ====================

@app.route('/teacher')
@teacher_required
def teacher_dashboard():
    db = database.get_db()
    classes = db.execute("SELECT * FROM classes WHERE teacher_id = ?", (session['user_id'],)).fetchall()
    subjects = db.execute("SELECT * FROM subjects WHERE teacher_id = ?", (session['user_id'],)).fetchall()
    assignments = db.execute('''SELECT a.*, c.name as class_name, s.name as subject_name
        FROM assignments a JOIN classes c ON a.class_id = c.id
        JOIN subjects s ON a.subject_id = s.id
        WHERE a.teacher_id = ? ORDER BY a.created_at DESC''', (session['user_id'],)).fetchall()
    return render_template('teacher/dashboard.html', classes=classes, subjects=subjects, assignments=assignments)

@app.route('/teacher/students')
@teacher_required
def teacher_students():
    db = database.get_db()
    class_id = request.args.get('class_id')
    if class_id:
        students = db.execute('''SELECT u.* FROM users u
            JOIN classes c ON c.teacher_id = ?
            WHERE u.role = 'student' AND c.id = ?''', (session['user_id'], class_id)).fetchall()
    else:
        students = db.execute('''SELECT u.* FROM users u
            JOIN classes c ON c.teacher_id = ?
            WHERE u.role = 'student' AND c.id = ?''', (session['user_id'], 1)).fetchall()
    return jsonify([dict(s) for s in students])

@app.route('/teacher/classes/<int:class_id>/students')
@teacher_required
def class_students(class_id):
    db = database.get_db()
    students = db.execute('''SELECT u.* FROM users u
        WHERE u.id IN (SELECT id FROM users WHERE role = 'student')''').fetchall()
    return jsonify([dict(s) for s in students])

@app.route('/teacher/grades', methods=['GET', 'POST'])
@teacher_required
def teacher_grades():
    db = database.get_db()
    classes = db.execute("SELECT * FROM classes WHERE teacher_id = ?", (session['user_id'],)).fetchall()
    subjects = db.execute("SELECT * FROM subjects WHERE teacher_id = ?", (session['user_id'],)).fetchall()
    
    if request.method == 'POST':
        student_id = request.form.get('student_id')
        subject_id = request.form.get('subject_id')
        grade = request.form.get('grade')
        date = request.form.get('date', datetime.now().strftime('%Y-%m-%d'))
        comment = request.form.get('comment', '')
        db.execute("INSERT INTO grades (student_id, subject_id, grade, date, teacher_id, comment) VALUES (?, ?, ?, ?, ?, ?)",
                   (student_id, subject_id, grade, date, session['user_id'], comment))
        db.commit()
        flash("Baho qo'yildi!", 'success')
        return redirect(url_for('teacher_grades'))
    
    selected_class = request.args.get('class_id')
    selected_subject = request.args.get('subject_id')
    grades_data = []
    students = []
    
    if selected_class:
        students = db.execute('''SELECT u.* FROM users u
            JOIN student_classes sc ON u.id = sc.student_id
            WHERE u.role = 'student' AND sc.class_id = ?''', (selected_class,)).fetchall()
        if selected_subject:
            grades_data = db.execute('''SELECT g.*, u.full_name as student_name, s.name as subject_name
                FROM grades g JOIN users u ON g.student_id = u.id
                JOIN subjects s ON g.subject_id = s.id
                WHERE g.subject_id = ? ORDER BY g.date DESC''', (selected_subject,)).fetchall()
    
    return render_template('teacher/grades.html', classes=classes, subjects=subjects, 
                          grades=grades_data, students=students,
                          selected_class=selected_class, selected_subject=selected_subject)

@app.route('/teacher/attendance', methods=['GET', 'POST'])
@teacher_required
def teacher_attendance():
    db = database.get_db()
    classes = db.execute("SELECT * FROM classes WHERE teacher_id = ?", (session['user_id'],)).fetchall()
    subjects = db.execute("SELECT * FROM subjects WHERE teacher_id = ?", (session['user_id'],)).fetchall()
    
    if request.method == 'POST':
        student_id = request.form.get('student_id')
        subject_id = request.form.get('subject_id')
        date = request.form.get('date', datetime.now().strftime('%Y-%m-%d'))
        status = request.form.get('status')
        db.execute("INSERT INTO attendance (student_id, subject_id, date, status, teacher_id) VALUES (?, ?, ?, ?, ?)",
                   (student_id, subject_id, date, status, session['user_id']))
        db.commit()
        flash("Davomat belgilandi!", 'success')
        return redirect(url_for('teacher_attendance'))
    
    selected_class = request.args.get('class_id')
    selected_subject = request.args.get('subject_id')
    attendance_data = []
    students = []
    
    if selected_class:
        students = db.execute('''SELECT u.* FROM users u
            JOIN student_classes sc ON u.id = sc.student_id
            WHERE u.role = 'student' AND sc.class_id = ?''', (selected_class,)).fetchall()
        if selected_subject:
            attendance_data = db.execute('''SELECT a.*, u.full_name as student_name, s.name as subject_name
                FROM attendance a JOIN users u ON a.student_id = u.id
                JOIN subjects s ON a.subject_id = s.id
                WHERE a.subject_id = ? ORDER BY a.date DESC''', (selected_subject,)).fetchall()
    
    return render_template('teacher/attendance.html', classes=classes, subjects=subjects,
                          attendance=attendance_data, students=students,
                          selected_class=selected_class, selected_subject=selected_subject)

@app.route('/teacher/assignments', methods=['GET', 'POST'])
@teacher_required
def teacher_assignments():
    db = database.get_db()
    classes = db.execute("SELECT * FROM classes WHERE teacher_id = ?", (session['user_id'],)).fetchall()
    subjects = db.execute("SELECT * FROM subjects WHERE teacher_id = ?", (session['user_id'],)).fetchall()
    
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        subject_id = request.form.get('subject_id')
        class_id = request.form.get('class_id')
        deadline = request.form.get('deadline')
        db.execute("INSERT INTO assignments (title, description, subject_id, class_id, teacher_id, deadline) VALUES (?, ?, ?, ?, ?, ?)",
                   (title, description, subject_id, class_id, session['user_id'], deadline))
        db.commit()
        flash("Topshiriq berildi!", 'success')
        return redirect(url_for('teacher_assignments'))
    
    assignments = db.execute('''SELECT a.*, c.name as class_name, s.name as subject_name
        FROM assignments a JOIN classes c ON a.class_id = c.id
        JOIN subjects s ON a.subject_id = s.id
        WHERE a.teacher_id = ? ORDER BY a.created_at DESC''', (session['user_id'],)).fetchall()
    
    return render_template('teacher/assignments.html', classes=classes, subjects=subjects, assignments=assignments)

@app.route('/teacher/assignment/<int:id>')
@teacher_required
def assignment_detail(id):
    db = database.get_db()
    assignment = db.execute('''SELECT a.*, c.name as class_name, s.name as subject_name
        FROM assignments a JOIN classes c ON a.class_id = c.id
        JOIN subjects s ON a.subject_id = s.id WHERE a.id = ?''', (id,)).fetchone()
    submissions = db.execute('''SELECT sub.*, u.full_name as student_name
        FROM submissions sub JOIN users u ON sub.student_id = u.id
        WHERE sub.assignment_id = ? ORDER BY sub.submitted_at DESC''', (id,)).fetchall()
    return render_template('teacher/assignment_detail.html', assignment=assignment, submissions=submissions)

@app.route('/teacher/submission/<int:id>/grade', methods=['POST'])
@teacher_required
def grade_submission(id):
    grade = request.form.get('grade')
    comment = request.form.get('comment', '')
    db = database.get_db()
    db.execute("UPDATE submissions SET grade = ?, comment = ? WHERE id = ?", (grade, comment, id))
    db.commit()
    flash("Topshiriq baholandi!", 'success')
    return redirect(request.referrer or url_for('teacher_dashboard'))

@app.route('/teacher/reports')
@teacher_required
def teacher_reports():
    db = database.get_db()
    classes = db.execute("SELECT * FROM classes WHERE teacher_id = ?", (session['user_id'],)).fetchall()
    subjects = db.execute("SELECT * FROM subjects WHERE teacher_id = ?", (session['user_id'],)).fetchall()
    
    selected_class = request.args.get('class_id')
    selected_subject = request.args.get('subject_id')
    selected_student = request.args.get('student_id')
    
    students = []
    grade_report = []
    attendance_report = []
    assignment_report = []
    student_info = None
    
    if selected_class and selected_subject:
        students = db.execute('''SELECT u.* FROM users u
            JOIN student_classes sc ON u.id = sc.student_id
            WHERE u.role = 'student' AND sc.class_id = ?''', (selected_class,)).fetchall()
        
        if selected_student:
            student_info = db.execute("SELECT * FROM users WHERE id = ?", (selected_student,)).fetchone()
            
            grade_report = db.execute('''SELECT g.*, s.name as subject_name, u2.full_name as teacher_name
                FROM grades g JOIN subjects s ON g.subject_id = s.id
                JOIN users u2 ON g.teacher_id = u2.id
                WHERE g.student_id = ? AND g.subject_id = ?
                ORDER BY g.date DESC''', (selected_student, selected_subject)).fetchall()
            
            attendance_report = db.execute('''SELECT a.*, s.name as subject_name
                FROM attendance a JOIN subjects s ON a.subject_id = s.id
                WHERE a.student_id = ? AND a.subject_id = ?
                ORDER BY a.date DESC''', (selected_student, selected_subject)).fetchall()
            
            assignment_report = db.execute('''SELECT asn.title as assignment_title, sub.*, s.name as subject_name
                FROM submissions sub JOIN assignments asn ON sub.assignment_id = asn.id
                JOIN subjects s ON asn.subject_id = s.id
                WHERE sub.student_id = ? AND asn.subject_id = ?
                ORDER BY sub.submitted_at DESC''', (selected_student, selected_subject)).fetchall()
    
    return render_template('teacher/reports.html', classes=classes, subjects=subjects,
                          students=students, grade_report=grade_report,
                          attendance_report=attendance_report,
                          assignment_report=assignment_report,
                          student_info=student_info,
                          selected_class=selected_class, selected_subject=selected_subject,
                          selected_student=selected_student)

# ==================== MANAGEMENT ROUTES ====================

@app.route('/teacher/manage/students', methods=['GET', 'POST'])
@teacher_required
def manage_students():
    db = database.get_db()
    classes = db.execute("SELECT * FROM classes WHERE teacher_id = ?", (session['user_id'],)).fetchall()
    
    if request.method == 'POST':
        action = request.form.get('action', 'add')
        
        if action == 'add':
            full_name = request.form.get('full_name')
            username = request.form.get('username')
            password = request.form.get('password')
            class_id = request.form.get('class_id')
            
            existing = db.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if existing:
                flash("Bu login band!", 'danger')
            else:
                cursor = db.execute("INSERT INTO users (username, password, full_name, role) VALUES (?, ?, ?, ?)",
                                   (username, generate_password_hash(password), full_name, 'student'))
                student_id = cursor.lastrowid
                if class_id:
                    db.execute("INSERT OR REPLACE INTO student_classes (student_id, class_id) VALUES (?, ?)",
                              (student_id, class_id))
                db.commit()
                flash(f"O'quvchi {full_name} qo'shildi!", 'success')
        
        elif action == 'edit':
            student_id = request.form.get('student_id')
            full_name = request.form.get('full_name')
            class_id = request.form.get('class_id')
            db.execute("UPDATE users SET full_name = ? WHERE id = ? AND role = 'student'",
                      (full_name, student_id))
            db.execute("INSERT OR REPLACE INTO student_classes (student_id, class_id) VALUES (?, ?)",
                      (student_id, class_id))
            db.commit()
            flash("O'quvchi ma'lumotlari yangilandi!", 'success')
        
        elif action == 'delete':
            student_id = request.form.get('student_id')
            db.execute("DELETE FROM student_classes WHERE student_id = ?", (student_id,))
            db.execute("DELETE FROM grades WHERE student_id = ?", (student_id,))
            db.execute("DELETE FROM attendance WHERE student_id = ?", (student_id,))
            db.execute("DELETE FROM submissions WHERE student_id = ?", (student_id,))
            db.execute("DELETE FROM users WHERE id = ? AND role = 'student'", (student_id,))
            db.commit()
            flash("O'quvchi o'chirildi!", 'success')
        
        return redirect(url_for('manage_students'))
    
    students = db.execute('''SELECT u.*, sc.class_id, c.name as class_name
        FROM users u
        LEFT JOIN student_classes sc ON u.id = sc.student_id
        LEFT JOIN classes c ON sc.class_id = c.id
        WHERE u.role = 'student'
        ORDER BY u.full_name''').fetchall()
    
    return render_template('teacher/manage_students.html', students=students, classes=classes)

@app.route('/teacher/manage/classes', methods=['GET', 'POST'])
@teacher_required
def manage_classes():
    db = database.get_db()
    
    if request.method == 'POST':
        action = request.form.get('action', 'add')
        
        if action == 'add':
            name = request.form.get('name')
            db.execute("INSERT INTO classes (name, teacher_id) VALUES (?, ?)",
                      (name, session['user_id']))
            db.commit()
            flash(f"Sinf {name} qo'shildi!", 'success')
        
        elif action == 'edit':
            class_id = request.form.get('class_id')
            name = request.form.get('name')
            db.execute("UPDATE classes SET name = ? WHERE id = ? AND teacher_id = ?",
                      (name, class_id, session['user_id']))
            db.commit()
            flash("Sinf nomi yangilandi!", 'success')
        
        elif action == 'delete':
            class_id = request.form.get('class_id')
            db.execute("DELETE FROM student_classes WHERE class_id = ?", (class_id,))
            db.execute("DELETE FROM subjects WHERE class_id = ?", (class_id,))
            db.execute("DELETE FROM assignments WHERE class_id = ?", (class_id,))
            db.execute("DELETE FROM classes WHERE id = ? AND teacher_id = ?",
                      (class_id, session['user_id']))
            db.commit()
            flash("Sinf o'chirildi!", 'success')
        
        return redirect(url_for('manage_classes'))
    
    classes = db.execute('''SELECT c.*, (SELECT COUNT(*) FROM student_classes WHERE class_id = c.id) as student_count
        FROM classes c WHERE c.teacher_id = ? ORDER BY c.name''', (session['user_id'],)).fetchall()
    
    return render_template('teacher/manage_classes.html', classes=classes)

@app.route('/teacher/manage/subjects', methods=['GET', 'POST'])
@teacher_required
def manage_subjects():
    db = database.get_db()
    classes = db.execute("SELECT * FROM classes WHERE teacher_id = ?", (session['user_id'],)).fetchall()
    
    if request.method == 'POST':
        action = request.form.get('action', 'add')
        
        if action == 'add':
            name = request.form.get('name')
            class_id = request.form.get('class_id')
            db.execute("INSERT INTO subjects (name, teacher_id, class_id) VALUES (?, ?, ?)",
                      (name, session['user_id'], class_id))
            db.commit()
            flash(f"Fan {name} qo'shildi!", 'success')
        
        elif action == 'edit':
            subject_id = request.form.get('subject_id')
            name = request.form.get('name')
            class_id = request.form.get('class_id')
            db.execute("UPDATE subjects SET name = ?, class_id = ? WHERE id = ? AND teacher_id = ?",
                      (name, class_id, subject_id, session['user_id']))
            db.commit()
            flash("Fan yangilandi!", 'success')
        
        elif action == 'delete':
            subject_id = request.form.get('subject_id')
            db.execute("DELETE FROM grades WHERE subject_id = ?", (subject_id,))
            db.execute("DELETE FROM attendance WHERE subject_id = ?", (subject_id,))
            db.execute("DELETE FROM assignments WHERE subject_id = ?", (subject_id,))
            db.execute("DELETE FROM subjects WHERE id = ? AND teacher_id = ?",
                      (subject_id, session['user_id']))
            db.commit()
            flash("Fan o'chirildi!", 'success')
        
        return redirect(url_for('manage_subjects'))
    
    subjects = db.execute('''SELECT s.*, c.name as class_name
        FROM subjects s JOIN classes c ON s.class_id = c.id
        WHERE s.teacher_id = ? ORDER BY s.name''', (session['user_id'],)).fetchall()
    
    return render_template('teacher/manage_subjects.html', subjects=subjects, classes=classes)


# ==================== STUDENT ROUTES ====================

@app.route('/student')
@login_required
def student_dashboard():
    if session['role'] != 'student':
        flash("Faqat o'quvchilar uchun", 'danger')
        return redirect(url_for('index'))
    db = database.get_db()
    student_id = session['user_id']
    
    grades = db.execute('''SELECT g.*, s.name as subject_name, u.full_name as teacher_name
        FROM grades g JOIN subjects s ON g.subject_id = s.id
        JOIN users u ON g.teacher_id = u.id
        WHERE g.student_id = ? ORDER BY g.date DESC LIMIT 10''', (student_id,)).fetchall()
    
    attendance = db.execute('''SELECT a.*, s.name as subject_name
        FROM attendance a JOIN subjects s ON a.subject_id = s.id
        WHERE a.student_id = ? ORDER BY a.date DESC LIMIT 10''', (student_id,)).fetchall()
    
    assignments = db.execute('''SELECT a.*, c.name as class_name, s.name as subject_name,
        (SELECT grade FROM submissions WHERE assignment_id = a.id AND student_id = ?) as my_grade
        FROM assignments a JOIN classes c ON a.class_id = c.id
        JOIN subjects s ON a.subject_id = s.id
        WHERE a.class_id IN (SELECT id FROM classes)
        ORDER BY a.deadline DESC''', (student_id,)).fetchall()
    
    return render_template('student/dashboard.html', grades=grades, attendance=attendance, assignments=assignments)

@app.route('/student/grades')
@login_required
def student_grades():
    if session['role'] != 'student':
        return redirect(url_for('index'))
    db = database.get_db()
    grades = db.execute('''SELECT g.*, s.name as subject_name, u.full_name as teacher_name
        FROM grades g JOIN subjects s ON g.subject_id = s.id
        JOIN users u ON g.teacher_id = u.id
        WHERE g.student_id = ? ORDER BY g.date DESC''', (session['user_id'],)).fetchall()
    return render_template('student/grades.html', grades=grades)

@app.route('/student/attendance')
@login_required
def student_attendance():
    if session['role'] != 'student':
        return redirect(url_for('index'))
    db = database.get_db()
    attendance = db.execute('''SELECT a.*, s.name as subject_name
        FROM attendance a JOIN subjects s ON a.subject_id = s.id
        WHERE a.student_id = ? ORDER BY a.date DESC''', (session['user_id'],)).fetchall()
    return render_template('student/attendance.html', attendance=attendance)

@app.route('/student/assignments')
@login_required
def student_assignments():
    if session['role'] != 'student':
        return redirect(url_for('index'))
    db = database.get_db()
    assignments = db.execute('''SELECT a.*, c.name as class_name, s.name as subject_name
        FROM assignments a JOIN classes c ON a.class_id = c.id
        JOIN subjects s ON a.subject_id = s.id
        WHERE a.class_id IN (SELECT id FROM classes)
        ORDER BY a.deadline DESC''', ()).fetchall()
    
    submissions = db.execute("SELECT * FROM submissions WHERE student_id = ?", (session['user_id'],)).fetchall()
    submitted_ids = [s['assignment_id'] for s in submissions]
    
    return render_template('student/assignments.html', assignments=assignments, 
                          submissions=submissions, submitted_ids=submitted_ids)

@app.route('/student/submit/<int:assignment_id>', methods=['POST'])
@login_required
def submit_assignment(assignment_id):
    content = request.form.get('content', '')
    db = database.get_db()
    db.execute("INSERT INTO submissions (assignment_id, student_id, content) VALUES (?, ?, ?)",
               (assignment_id, session['user_id'], content))
    db.commit()
    flash("Topshiriq topshirildi!", 'success')
    return redirect(url_for('student_assignments'))

@app.route('/student/report')
@login_required
def student_report():
    if session['role'] != 'student':
        return redirect(url_for('index'))
    db = database.get_db()
    student_id = session['user_id']
    
    subjects = db.execute('''SELECT DISTINCT s.* FROM subjects s
        JOIN grades g ON g.subject_id = s.id
        WHERE g.student_id = ?''', (student_id,)).fetchall()
    
    report_data = []
    for subj in subjects:
        grades = db.execute("SELECT grade FROM grades WHERE student_id = ? AND subject_id = ?",
                          (student_id, subj['id'])).fetchall()
        avg_grade = round(sum(g['grade'] for g in grades) / len(grades), 1) if grades else 0
        
        attendance_count = db.execute('''SELECT status, COUNT(*) as cnt FROM attendance
            WHERE student_id = ? AND subject_id = ? GROUP BY status''', (student_id, subj['id'])).fetchall()
        
        report_data.append({
            'subject': subj['name'],
            'avg_grade': avg_grade,
            'grades_count': len(grades),
            'attendance': {a['status']: a['cnt'] for a in attendance_count}
        })
    
    return render_template('student/report.html', report_data=report_data)

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    db = database.get_db()
    if request.method == 'POST':
        full_name = request.form.get('full_name')
        password = request.form.get('password')
        db.execute("UPDATE users SET full_name = ? WHERE id = ?", (full_name, session['user_id']))
        if password:
            db.execute("UPDATE users SET password = ? WHERE id = ?",
                      (generate_password_hash(password), session['user_id']))
        db.commit()
        session['full_name'] = full_name
        flash("Ma'lumotlar yangilandi!", 'success')
        return redirect(url_for('profile'))
    
    user = db.execute("SELECT * FROM users WHERE id = ?", (session['user_id'],)).fetchone()
    return render_template('profile.html', user=user)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
