from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from pathlib import Path
import csv
import io

app = Flask(__name__)
app.config["SECRET_KEY"] = "demo-secret-key"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///survey_demo.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

QUESTION_COUNT = 48

# デモ用の簡易スコア定義
# 48問を4ブロックに分け、2種類の2軸プロットを作る仮実装です。
# 本番では旧PHP/Zend Frameworkの集計ロジックへ置き換えます。
PLOT_A_X = [f"Q{i}" for i in range(1, 13)]
PLOT_A_Y = [f"Q{i}" for i in range(13, 25)]
PLOT_B_X = [f"Q{i}" for i in range(25, 37)]
PLOT_B_Y = [f"Q{i}" for i in range(37, 49)]


class School(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)


class Club(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    school_id = db.Column(db.Integer, db.ForeignKey("school.id"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    school = db.relationship("School", backref="clubs")

    __table_args__ = (
        db.UniqueConstraint("school_id", "name", name="uq_school_club"),
    )


class Measurement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    school_id = db.Column(db.Integer, db.ForeignKey("school.id"), nullable=False)
    club_id = db.Column(db.Integer, db.ForeignKey("club.id"), nullable=False)
    measured_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    school = db.relationship("School")
    club = db.relationship("Club")


class StudentResponse(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    measurement_id = db.Column(db.Integer, db.ForeignKey("measurement.id"), nullable=False)
    student_name = db.Column(db.String(120), nullable=False)
    grade = db.Column(db.String(20), nullable=True)
    answers_json = db.Column(db.JSON, nullable=False)
    measurement = db.relationship("Measurement", backref="responses")


def parse_answer(value):
    """Google Form由来の回答値を1-5整数として扱う簡易版。"""
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f"回答値 '{value}' は整数ではありません")
    if not 1 <= n <= 5:
        raise ValueError(f"回答値 '{value}' は1〜5の範囲外です")
    return n


def average_questions(answers, keys):
    return round(sum(answers[q] for q in keys) / len(keys), 2)


def score_student(answers):
    return {
        "plot_a": {
            "x": average_questions(answers, PLOT_A_X),
            "y": average_questions(answers, PLOT_A_Y),
        },
        "plot_b": {
            "x": average_questions(answers, PLOT_B_X),
            "y": average_questions(answers, PLOT_B_Y),
        },
    }


def pattern_label(x, y):
    # 実案件では旧コードのパターン判定ロジックへ置換
    if x >= 3.5 and y >= 3.5:
        return "A：両軸とも高い"
    if x >= 3.5 and y < 3.5:
        return "B：X軸優位"
    if x < 3.5 and y >= 3.5:
        return "C：Y軸優位"
    return "D：両軸とも要フォロー"


def team_average(responses):
    if not responses:
        return {
            "plot_a": {"x": 0, "y": 0},
            "plot_b": {"x": 0, "y": 0},
        }

    result = {}
    for plot_name in ("plot_a", "plot_b"):
        xs, ys = [], []
        for row in responses:
            score = score_student(row.answers_json)[plot_name]
            xs.append(score["x"])
            ys.append(score["y"])
        result[plot_name] = {
            "x": round(sum(xs) / len(xs), 2),
            "y": round(sum(ys) / len(ys), 2),
        }
    return result


@app.route("/")
def index():
    schools = School.query.order_by(School.name).all()
    measurements = Measurement.query.order_by(Measurement.measured_at.desc()).all()
    return render_template("index.html", schools=schools, measurements=measurements)


@app.post("/upload")
def upload_csv():
    file = request.files.get("csv_file")
    school_name = request.form.get("school_name", "").strip()
    club_name = request.form.get("club_name", "").strip()

    if not file or not file.filename:
        flash("CSVファイルを選択してください。", "error")
        return redirect(url_for("index"))
    if not school_name or not club_name:
        flash("学校名と部活名を入力してください。", "error")
        return redirect(url_for("index"))

    try:
        school = School.query.filter_by(name=school_name).first()
        if school is None:
            school = School(name=school_name)
            db.session.add(school)
            db.session.flush()

        club = Club.query.filter_by(school_id=school.id, name=club_name).first()
        if club is None:
            club = Club(school_id=school.id, name=club_name)
            db.session.add(club)
            db.session.flush()

        measurement = Measurement(
            school_id=school.id,
            club_id=club.id,
            measured_at=datetime.utcnow()
        )
        db.session.add(measurement)
        db.session.flush()

        text = file.stream.read().decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))

        required = {"student_name", "grade"} | {f"Q{i}" for i in range(1, QUESTION_COUNT + 1)}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError("CSVに必要な列がありません: " + ", ".join(sorted(missing)))

        count = 0
        for line_no, row in enumerate(reader, start=2):
            name = (row.get("student_name") or "").strip()
            if not name:
                raise ValueError(f"{line_no}行目: student_name が空です")

            answers = {}
            for i in range(1, QUESTION_COUNT + 1):
                key = f"Q{i}"
                answers[key] = parse_answer(row.get(key))

            db.session.add(StudentResponse(
                measurement_id=measurement.id,
                student_name=name,
                grade=(row.get("grade") or "").strip(),
                answers_json=answers
            ))
            count += 1

        db.session.commit()
        flash(f"{count}名分を登録しました。", "success")
        return redirect(url_for("measurement", measurement_id=measurement.id))

    except Exception as e:
        db.session.rollback()
        flash(f"CSV取込に失敗しました: {e}", "error")
        return redirect(url_for("index"))


@app.route("/measurements/<int:measurement_id>")
def measurement(measurement_id):
    m = Measurement.query.get_or_404(measurement_id)
    grade = request.args.get("grade", "").strip()

    query = StudentResponse.query.filter_by(measurement_id=m.id)
    if grade:
        query = query.filter_by(grade=grade)

    responses = query.order_by(StudentResponse.grade, StudentResponse.student_name).all()
    grades = sorted({
        r.grade for r in StudentResponse.query.filter_by(measurement_id=m.id).all()
        if r.grade
    })

    return render_template(
        "measurement.html",
        measurement=m,
        responses=responses,
        grades=grades,
        selected_grade=grade
    )


@app.route("/reports/<int:response_id>")
def report(response_id):
    response = StudentResponse.query.get_or_404(response_id)
    measurement = response.measurement

    scores = score_student(response.answers_json)
    all_responses = StudentResponse.query.filter_by(measurement_id=measurement.id).all()
    team_scores = team_average(all_responses)

    question_rows = []
    for i in range(1, QUESTION_COUNT + 1):
        key = f"Q{i}"
        value = response.answers_json[key]
        question_rows.append({
            "question": key,
            "score": value,
            "evaluation": "強み" if value >= 4 else "標準" if value == 3 else "要確認"
        })

    return render_template(
        "report.html",
        response=response,
        measurement=measurement,
        scores=scores,
        team_scores=team_scores,
        pattern_a=pattern_label(scores["plot_a"]["x"], scores["plot_a"]["y"]),
        pattern_b=pattern_label(scores["plot_b"]["x"], scores["plot_b"]["y"]),
        question_rows=question_rows
    )


@app.cli.command("init-db")
def init_db():
    db.create_all()
    print("DB initialized.")


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)
