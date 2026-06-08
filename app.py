import json
import os
from flask import Flask, render_template, request, jsonify
from ollama import chat
from agent.tools import load_data, query_dispenses, generate_report, _last_result
from agent.orchestrator import SYSTEM_PROMPT, TOOL_SCHEMAS

app = Flask(__name__)
MODEL = 'qwen3.5:9b'


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/query', methods=['POST'])
def api_query():
    user_question = (request.json or {}).get('question', '').strip()
    if not user_question:
        return jsonify({'error': 'No question provided'}), 400

    captured = {'insights': '', 'report_path': ''}

    def capture_generate_report(**kw):
        path = generate_report(**kw)
        captured['insights'] = kw.get('insights', '')
        captured['report_path'] = path
        return path

    tool_map = {
        'load_data':       lambda **_: load_data(),
        'query_dispenses': lambda **kw: query_dispenses(**kw),
        'generate_report': capture_generate_report,
    }

    messages = [
        {'role': 'system', 'content': SYSTEM_PROMPT},
        {'role': 'user',   'content': user_question},
    ]

    agent_message = ''
    try:
        while True:
            response = chat(model=MODEL, messages=messages, tools=TOOL_SCHEMAS)
            messages.append(response.message)

            if not response.message.tool_calls:
                agent_message = response.message.content or ''
                break

            for tool_call in response.message.tool_calls:
                fn_name = tool_call.function.name
                fn_args = tool_call.function.arguments or {}
                fn = tool_map.get(fn_name)
                result = fn(**fn_args) if fn else {'error': f'Unknown tool: {fn_name}'}
                messages.append({
                    'role': 'tool',
                    'content': json.dumps(result, default=str),
                })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

    return jsonify({
        'data':          dict(_last_result),
        'insights':      captured['insights'],
        'report_path':   captured['report_path'],
        'agent_message': agent_message,
    })


if __name__ == '__main__':
    app.run(debug=True, port=5000)
