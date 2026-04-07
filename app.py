import os
from dotenv import load_dotenv
load_dotenv()

from flask import Flask, request, jsonify, render_template, send_file
from werkzeug.utils import secure_filename
import tempfile
import json
import io

from processor import extract
from analyzer import analyze
from gemini_gen import generate_visuals
from database import init_db, save_report, get_all_reports, get_report, export_csv
from report_builder import build_pdf

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024  # 20MB

SUPPORTED = {'pdf', 'txt', 'md', 'markdown', 'png', 'jpg', 'jpeg', 'webp', 'docx', 'csv'}

init_db()


@app.route('/')
def index():
    return render_template('dashboard.html')


@app.route('/health')
def health():
    return jsonify({'status': 'ok'})


@app.route('/api/upload', methods=['POST'])
def upload():
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400

    file = request.files['file']
    if not file.filename:
        return jsonify({'error': 'Empty filename'}), 400

    ext = file.filename.rsplit('.', 1)[-1].lower()
    if ext not in SUPPORTED:
        return jsonify({'error': f'Unsupported file type: {ext}'}), 400

    with tempfile.NamedTemporaryFile(suffix=f'.{ext}', delete=False) as tmp:
        file.save(tmp.name)
        tmp_path = tmp.name

    try:
        # Step 1: Extract content
        extracted = extract(tmp_path)
        if extracted.get('error') and not extracted.get('text') and not extracted.get('image_b64'):
            return jsonify({'error': extracted['error']}), 422

        # Step 2: Analyze with Claude
        analysis = analyze(extracted, file.filename)
        if 'error' in analysis:
            return jsonify({'error': analysis['error']}), 500

        # Step 3: Save to DB
        report_id = save_report(
            filename=file.filename,
            file_type=ext,
            file_size=os.path.getsize(tmp_path),
            analysis=analysis,
            extraction_method=extracted.get('method', 'unknown')
        )

        return jsonify({
            'id': report_id,
            'filename': file.filename,
            'analysis': analysis
        })
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass


@app.route('/api/generate-visuals/<int:report_id>', methods=['POST'])
def gen_visuals(report_id):
    report = get_report(report_id)
    if not report:
        return jsonify({'error': 'Report not found'}), 404

    try:
        images = generate_visuals(report)
        return jsonify({'images': images, 'report_id': report_id})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/reports')
def list_reports():
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 20))
    reports = get_all_reports(page=page, per_page=per_page)
    return jsonify(reports)


@app.route('/api/reports/<int:report_id>')
def get_report_api(report_id):
    report = get_report(report_id)
    if not report:
        return jsonify({'error': 'Not found'}), 404
    return jsonify(report)


@app.route('/api/export/csv')
def export_csv_route():
    csv_data = export_csv()
    return send_file(
        io.BytesIO(csv_data.encode('utf-8')),
        mimetype='text/csv',
        as_attachment=True,
        download_name='reports_export.csv'
    )


@app.route('/api/export/pdf/<int:report_id>')
def export_pdf(report_id):
    report = get_report(report_id)
    if not report:
        return jsonify({'error': 'Report not found'}), 404
    pdf_bytes = build_pdf(report)
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'report_{report_id}.pdf'
    )


@app.route('/api/stats')
def stats():
    from database import get_stats
    return jsonify(get_stats())


if __name__ == '__main__':
    app.run(debug=True, port=5002)
