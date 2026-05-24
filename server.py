#!/usr/bin/env python3
import json
import sqlite3
import os
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'accounting.db')


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute('''CREATE TABLE IF NOT EXISTS accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        parent_id INTEGER,
        initial_balance INTEGER DEFAULT 0,
        direction INTEGER NOT NULL DEFAULT 1,
        FOREIGN KEY (parent_id) REFERENCES accounts(id) ON DELETE CASCADE
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        description TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS entry_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        entry_id INTEGER NOT NULL,
        account_id INTEGER NOT NULL,
        direction INTEGER NOT NULL,
        amount INTEGER NOT NULL,
        FOREIGN KEY (entry_id) REFERENCES entries(id) ON DELETE CASCADE,
        FOREIGN KEY (account_id) REFERENCES accounts(id)
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS exercises (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        description TEXT NOT NULL
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS exercise_answers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        exercise_id INTEGER NOT NULL,
        account_id INTEGER NOT NULL,
        direction INTEGER NOT NULL,
        amount INTEGER NOT NULL,
        FOREIGN KEY (exercise_id) REFERENCES exercises(id) ON DELETE CASCADE,
        FOREIGN KEY (account_id) REFERENCES accounts(id)
    )''')

    c.execute('SELECT COUNT(*) FROM accounts')
    if c.fetchone()[0] == 0:
        default_accounts = [
            ('1001', '库存现金', '资产', None, 0, 1),
            ('1002', '银行存款', '资产', None, 100000, 1),
            ('1122', '应收账款', '资产', None, 50000, 1),
            ('1123', '预付账款', '资产', None, 0, 1),
            ('1221', '其他应收款', '资产', None, 0, 1),
            ('1403', '原材料', '资产', None, 30000, 1),
            ('1405', '库存商品', '资产', None, 80000, 1),
            ('1601', '固定资产', '资产', None, 200000, 1),
            ('1602', '累计折旧', '资产', None, 50000, -1),
            ('2001', '短期借款', '负债', None, 50000, -1),
            ('2201', '应付票据', '负债', None, 0, -1),
            ('2202', '应付账款', '负债', None, 30000, -1),
            ('2203', '预收账款', '负债', None, 0, -1),
            ('2211', '应付职工薪酬', '负债', None, 0, -1),
            ('2221', '应交税费', '负债', None, 0, -1),
            ('2501', '长期借款', '负债', None, 100000, -1),
            ('4001', '实收资本', '所有者权益', None, 200000, -1),
            ('4002', '资本公积', '所有者权益', None, 10000, -1),
            ('4101', '盈余公积', '所有者权益', None, 20000, -1),
            ('4103', '本年利润', '所有者权益', None, 0, -1),
            ('4104', '利润分配', '所有者权益', None, 0, -1),
            ('6001', '主营业务收入', '收入', None, 0, -1),
            ('6051', '其他业务收入', '收入', None, 0, -1),
            ('6111', '投资收益', '收入', None, 0, -1),
            ('6301', '营业外收入', '收入', None, 0, -1),
            ('6401', '主营业务成本', '费用', None, 0, 1),
            ('6402', '其他业务成本', '费用', None, 0, 1),
            ('6403', '税金及附加', '费用', None, 0, 1),
            ('6601', '销售费用', '费用', None, 0, 1),
            ('6602', '管理费用', '费用', None, 0, 1),
            ('6603', '财务费用', '费用', None, 0, 1),
            ('6711', '营业外支出', '费用', None, 0, 1),
        ]
        c.executemany('INSERT INTO accounts (code, name, category, parent_id, initial_balance, direction) VALUES (?, ?, ?, ?, ?, ?)', default_accounts)

    c.execute('SELECT COUNT(*) FROM exercises')
    if c.fetchone()[0] == 0:
        exercises_data = [
            {
                'desc': '从银行提取现金5000元备用。',
                'answers': [
                    ('1001', 1, 5000),
                    ('1002', -1, 5000),
                ]
            },
            {
                'desc': '收到投资者投入资本100000元，存入银行。',
                'answers': [
                    ('1002', 1, 100000),
                    ('4001', -1, 100000),
                ]
            },
            {
                'desc': '购入原材料一批，价款20000元，增值税进项税额2600元，款项尚未支付。',
                'answers': [
                    ('1403', 1, 20000),
                    ('2221', 1, 2600),
                    ('2202', -1, 22600),
                ]
            },
            {
                'desc': '销售商品一批，价款50000元，增值税销项税额6500元，款项已收存银行。',
                'answers': [
                    ('1002', 1, 56500),
                    ('6001', -1, 50000),
                    ('2221', -1, 6500),
                ]
            },
            {
                'desc': '用银行存款偿还前欠货款30000元。',
                'answers': [
                    ('2202', 1, 30000),
                    ('1002', -1, 30000),
                ]
            },
            {
                'desc': '计提本月管理人员工资10000元。',
                'answers': [
                    ('6602', 1, 10000),
                    ('2211', -1, 10000),
                ]
            },
            {
                'desc': '用银行存款支付本月水电费2000元。',
                'answers': [
                    ('6602', 1, 2000),
                    ('1002', -1, 2000),
                ]
            },
            {
                'desc': '结转本月已销商品成本30000元。',
                'answers': [
                    ('6401', 1, 30000),
                    ('1405', -1, 30000),
                ]
            },
            {
                'desc': '从银行借入短期借款50000元，存入银行。',
                'answers': [
                    ('1002', 1, 50000),
                    ('2001', -1, 50000),
                ]
            },
            {
                'desc': '用银行存款购入不需要安装的设备一台，价款80000元。',
                'answers': [
                    ('1601', 1, 80000),
                    ('1002', -1, 80000),
                ]
            },
        ]

        for ex in exercises_data:
            c.execute('INSERT INTO exercises (description) VALUES (?)', (ex['desc'],))
            ex_id = c.lastrowid
            for code, direction, amount in ex['answers']:
                c.execute('SELECT id FROM accounts WHERE code = ?', (code,))
                acc_id = c.fetchone()[0]
                c.execute('INSERT INTO exercise_answers (exercise_id, account_id, direction, amount) VALUES (?, ?, ?, ?)',
                          (ex_id, acc_id, direction, amount))

    conn.commit()
    conn.close()


def row_to_dict(row):
    return dict(row) if row else None


def rows_to_dict_list(rows):
    return [dict(row) for row in rows]


class Handler(BaseHTTPRequestHandler):
    def send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def send_html(self, content, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(content.encode('utf-8'))

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)

        if path == '/' or path == '/index.html':
            with open(os.path.join(BASE_DIR, 'index.html'), 'r', encoding='utf-8') as f:
                self.send_html(f.read())
            return

        if path == '/api/accounts':
            conn = get_db()
            accounts = conn.execute('SELECT * FROM accounts ORDER BY code').fetchall()
            conn.close()
            self.send_json({'success': True, 'data': rows_to_dict_list(accounts)})
            return

        if path == '/api/accounts/tree':
            conn = get_db()
            accounts = conn.execute('SELECT * FROM accounts ORDER BY code').fetchall()
            conn.close()
            acc_list = rows_to_dict_list(accounts)
            acc_map = {a['id']: a for a in acc_list}
            for a in acc_list:
                a['children'] = []
            roots = []
            for a in acc_list:
                if a['parent_id'] and a['parent_id'] in acc_map:
                    acc_map[a['parent_id']]['children'].append(a)
                else:
                    roots.append(a)
            self.send_json({'success': True, 'data': roots})
            return

        if path == '/api/trial-balance':
            conn = get_db()
            c = conn.cursor()
            c.execute('''
                SELECT 
                    a.id, a.code, a.name, a.category, a.direction, a.initial_balance,
                    COALESCE(SUM(CASE WHEN ei.direction = 1 THEN ei.amount ELSE 0 END), 0) as debit_amount,
                    COALESCE(SUM(CASE WHEN ei.direction = -1 THEN ei.amount ELSE 0 END), 0) as credit_amount
                FROM accounts a
                LEFT JOIN entry_items ei ON a.id = ei.account_id
                GROUP BY a.id
                ORDER BY a.code
            ''')
            rows = c.fetchall()
            result = []
            total = {'initial_debit': 0, 'initial_credit': 0, 'debit': 0, 'credit': 0, 'ending_debit': 0, 'ending_credit': 0}
            for r in rows:
                initial = r['initial_balance']
                debit = r['debit_amount']
                credit = r['credit_amount']
                category = r['category']
                direction = r['direction']

                normalized_initial = initial * direction

                if category in ('资产', '费用'):
                    ending = normalized_initial + debit - credit
                else:
                    ending = normalized_initial + credit - debit

                initial_debit = normalized_initial if normalized_initial > 0 else 0
                initial_credit = abs(normalized_initial) if normalized_initial < 0 else 0
                ending_debit = ending if ending > 0 else 0
                ending_credit = abs(ending) if ending < 0 else 0

                total['initial_debit'] += initial_debit
                total['initial_credit'] += initial_credit
                total['debit'] += debit
                total['credit'] += credit
                total['ending_debit'] += ending_debit
                total['ending_credit'] += ending_credit

                result.append({
                    'id': r['id'],
                    'code': r['code'],
                    'name': r['name'],
                    'category': category,
                    'initial_balance': normalized_initial,
                    'debit_amount': debit,
                    'credit_amount': credit,
                    'ending_balance': ending,
                })
            conn.close()
            self.send_json({'success': True, 'data': result, 'total': total})
            return

        if path == '/api/entries':
            conn = get_db()
            entries = conn.execute('SELECT * FROM entries ORDER BY created_at DESC').fetchall()
            result = []
            for e in entries:
                items = conn.execute('''
                    SELECT ei.*, a.code, a.name, a.category
                    FROM entry_items ei
                    JOIN accounts a ON ei.account_id = a.id
                    WHERE ei.entry_id = ?
                ''', (e['id'],)).fetchall()
                ed = row_to_dict(e)
                ed['items'] = rows_to_dict_list(items)
                result.append(ed)
            conn.close()
            self.send_json({'success': True, 'data': result})
            return

        if path == '/api/exercises':
            conn = get_db()
            exercises = conn.execute('SELECT * FROM exercises').fetchall()
            result = []
            for ex in exercises:
                answers = conn.execute('''
                    SELECT ea.*, a.code, a.name
                    FROM exercise_answers ea
                    JOIN accounts a ON ea.account_id = a.id
                    WHERE ea.exercise_id = ?
                ''', (ex['id'],)).fetchall()
                ed = row_to_dict(ex)
                ed['answers'] = rows_to_dict_list(answers)
                result.append(ed)
            conn.close()
            self.send_json({'success': True, 'data': result})
            return

        if path == '/api/exercises/random':
            conn = get_db()
            ex = conn.execute('SELECT * FROM exercises ORDER BY RANDOM() LIMIT 1').fetchone()
            if ex:
                answers = conn.execute('''
                    SELECT ea.*, a.code, a.name
                    FROM exercise_answers ea
                    JOIN accounts a ON ea.account_id = a.id
                    WHERE ea.exercise_id = ?
                ''', (ex['id'],)).fetchall()
                ed = row_to_dict(ex)
                ed['answers'] = rows_to_dict_list(answers)
                conn.close()
                self.send_json({'success': True, 'data': ed})
            else:
                conn.close()
                self.send_json({'success': False, 'message': '没有练习题'})
            return

        self.send_json({'success': False, 'message': 'Not Found'}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8')
        data = json.loads(body) if body else {}

        if path == '/api/accounts':
            code = data.get('code')
            name = data.get('name')
            category = data.get('category')
            parent_id = data.get('parent_id')
            direction = data.get('direction', 1)
            initial_balance = data.get('initial_balance', 0)

            if not code or not name or not category:
                self.send_json({'success': False, 'message': '科目编码、名称、类别不能为空'})
                return

            conn = get_db()
            try:
                conn.execute('INSERT INTO accounts (code, name, category, parent_id, direction, initial_balance) VALUES (?, ?, ?, ?, ?, ?)',
                             (code, name, category, parent_id, direction, initial_balance))
                conn.commit()
                self.send_json({'success': True, 'message': '添加成功'})
            except sqlite3.IntegrityError:
                self.send_json({'success': False, 'message': '科目编码已存在'})
            finally:
                conn.close()
            return

        if path == '/api/entries':
            description = data.get('description', '')
            items = data.get('items', [])

            if not items or len(items) < 2:
                self.send_json({'success': False, 'message': '至少需要两条记录'})
                return

            debit_sum = sum(it['amount'] for it in items if it['direction'] == 1)
            credit_sum = sum(it['amount'] for it in items if it['direction'] == -1)

            if debit_sum != credit_sum:
                self.send_json({'success': False, 'message': f'分录不平衡，借方合计{debit_sum}，贷方合计{credit_sum}'}, status=400)
                return

            conn = get_db()
            try:
                c = conn.cursor()
                c.execute('INSERT INTO entries (description) VALUES (?)', (description,))
                entry_id = c.lastrowid
                for it in items:
                    c.execute('INSERT INTO entry_items (entry_id, account_id, direction, amount) VALUES (?, ?, ?, ?)',
                              (entry_id, it['account_id'], it['direction'], it['amount']))
                conn.commit()
                self.send_json({'success': True, 'message': '分录保存成功'})
            except Exception as e:
                conn.rollback()
                self.send_json({'success': False, 'message': str(e)})
            finally:
                conn.close()
            return

        if path == '/api/exercises/check':
            exercise_id = data.get('exercise_id')
            user_items = data.get('items', [])

            if not exercise_id:
                self.send_json({'success': False, 'message': '缺少练习题ID'})
                return

            conn = get_db()
            answers = conn.execute('SELECT * FROM exercise_answers WHERE exercise_id = ?', (exercise_id,)).fetchall()
            conn.close()

            ans_debit = sorted([a for a in answers if a['direction'] == 1], key=lambda x: x['account_id'])
            ans_credit = sorted([a for a in answers if a['direction'] == -1], key=lambda x: x['account_id'])

            user_debit = sorted([it for it in user_items if it['direction'] == 1], key=lambda x: x['account_id'])
            user_credit = sorted([it for it in user_items if it['direction'] == -1], key=lambda x: x['account_id'])

            correct_count = 0
            wrong_items = []
            missing_items = []
            extra_items = []

            for i, ans in enumerate(ans_debit):
                if i < len(user_debit):
                    user = user_debit[i]
                    if user['account_id'] == ans['account_id'] and user.get('amount', 0) == ans['amount']:
                        correct_count += 1
                    else:
                        wrong_items.append({
                            'key': (ans['account_id'], 1),
                            'expected': ans['amount'],
                            'actual': user.get('amount', 0),
                            'user_account_id': user['account_id']
                        })
                else:
                    missing_items.append({'key': (ans['account_id'], 1), 'expected': ans['amount']})

            for i in range(len(user_debit)):
                if i >= len(ans_debit):
                    user = user_debit[i]
                    extra_items.append({'key': (user['account_id'], 1), 'actual': user.get('amount', 0)})

            for i, ans in enumerate(ans_credit):
                if i < len(user_credit):
                    user = user_credit[i]
                    if user['account_id'] == ans['account_id'] and user.get('amount', 0) == ans['amount']:
                        correct_count += 1
                    else:
                        wrong_items.append({
                            'key': (ans['account_id'], -1),
                            'expected': ans['amount'],
                            'actual': user.get('amount', 0),
                            'user_account_id': user['account_id']
                        })
                else:
                    missing_items.append({'key': (ans['account_id'], -1), 'expected': ans['amount']})

            for i in range(len(user_credit)):
                if i >= len(ans_credit):
                    user = user_credit[i]
                    extra_items.append({'key': (user['account_id'], -1), 'actual': user.get('amount', 0)})

            total = len(ans_debit) + len(ans_credit)
            score = int(correct_count / total * 100) if total > 0 else 0

            self.send_json({
                'success': True,
                'score': score,
                'correct_count': correct_count,
                'total_count': total,
                'wrong_items': wrong_items,
                'missing_items': missing_items,
                'extra_items': extra_items,
            })
            return

        self.send_json({'success': False, 'message': 'Not Found'}, 404)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path.startswith('/api/entries/'):
            entry_id = path.split('/')[-1]
            if not entry_id.isdigit():
                self.send_json({'success': False, 'message': '无效的ID'})
                return

            conn = get_db()
            try:
                conn.execute('DELETE FROM entries WHERE id = ?', (int(entry_id),))
                conn.commit()
                self.send_json({'success': True, 'message': '删除成功'})
            except Exception as e:
                conn.rollback()
                self.send_json({'success': False, 'message': str(e)})
            finally:
                conn.close()
            return

        if path.startswith('/api/accounts/'):
            acc_id = path.split('/')[-1]
            if not acc_id.isdigit():
                self.send_json({'success': False, 'message': '无效的ID'})
                return

            conn = get_db()
            try:
                conn.execute('DELETE FROM accounts WHERE id = ?', (int(acc_id),))
                conn.commit()
                self.send_json({'success': True, 'message': '删除成功'})
            except Exception as e:
                conn.rollback()
                self.send_json({'success': False, 'message': str(e)})
            finally:
                conn.close()
            return

        self.send_json({'success': False, 'message': 'Not Found'}, 404)

    def log_message(self, format, *args):
        pass


def main():
    init_db()
    server = HTTPServer(('127.0.0.1', 8080), Handler)
    print('会计分录练习工具已启动')
    print('请在浏览器中打开: http://localhost:8080')
    print('按 Ctrl+C 停止服务器')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n服务器已停止')
        server.server_close()
        sys.exit(0)


if __name__ == '__main__':
    main()
