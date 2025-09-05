import sqlite3
from config import DATABASE

skills = [(_,) for _ in ['Python', 'SQL', 'API', 'Telegram']]
statuses = [(_,) for _ in [
    'На этапе проектирования',
    'В процессе разработки',
    'Разработан. Готов к использованию.',
    'Обновлен',
    'Завершен. Не поддерживается'
]]

class DB_Manager:
    def __init__(self, database: str):
        self.database = database

    # Единая точка получения соединения с включёнными внешними ключами
    def __get_conn(self):
        conn = sqlite3.connect(self.database)
        conn.execute('PRAGMA foreign_keys = ON')
        return conn

    def create_tables(self):
        conn = self.__get_conn()
        with conn:
            # порядок создания: справочники -> сущности -> связи
            conn.execute('''CREATE TABLE IF NOT EXISTS status (
                status_id   INTEGER PRIMARY KEY,
                status_name TEXT UNIQUE NOT NULL
            )''')

            conn.execute('''CREATE TABLE IF NOT EXISTS skills (
                skill_id   INTEGER PRIMARY KEY,
                skill_name TEXT UNIQUE NOT NULL
            )''')

            conn.execute('''CREATE TABLE IF NOT EXISTS projects (
                project_id   INTEGER PRIMARY KEY,
                user_id      INTEGER,
                project_name TEXT NOT NULL,
                description  TEXT,
                url          TEXT,
                status_id    INTEGER,
                FOREIGN KEY(status_id) REFERENCES status(status_id)
            )''')

            # связи с каскадным удалением
            conn.execute('''CREATE TABLE IF NOT EXISTS project_skills (
                project_id INTEGER NOT NULL,
                skill_id   INTEGER NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE,
                FOREIGN KEY(skill_id)   REFERENCES skills(skill_id)   ON DELETE CASCADE,
                UNIQUE(project_id, skill_id)
            )''')

    def __executemany(self, sql, data):
        conn = self.__get_conn()
        with conn:
            conn.executemany(sql, data)

    def __executeone(self, sql, params=()):
        conn = self.__get_conn()
        with conn:
            conn.execute(sql, params)

    def __select_data(self, sql, data=tuple()):
        conn = self.__get_conn()
        with conn:
            cur = conn.cursor()
            cur.execute(sql, data)
            return cur.fetchall()

    def default_insert(self):
        # Гарантируем, что таблицы уже есть
        self.create_tables()
        self.__executemany('INSERT OR IGNORE INTO skills (skill_name) VALUES (?)', skills)
        self.__executemany('INSERT OR IGNORE INTO status (status_name) VALUES (?)', statuses)

    # ---- CRUD ----

    def insert_project(self, row):
        """
        row: кортеж (user_id, project_name, url, status_id)
        """
        sql = """INSERT INTO projects (user_id, project_name, url, status_id)
                 VALUES (?, ?, ?, ?)"""
        # поддержим как одиночную запись, так и список записей
        if isinstance(row, (list, tuple)) and row and isinstance(row[0], (list, tuple)):
            self.__executemany(sql, row)          # список кортежей
        else:
            self.__executeone(sql, row)           # одиночный кортеж

    def insert_skill(self, user_id, project_name, skill):
        # найдём проект
        res = self.__select_data(
            'SELECT project_id FROM projects WHERE project_name = ? AND user_id = ?',
            (project_name, user_id)
        )
        if not res:
            raise ValueError(f'Проект "{project_name}" пользователя {user_id} не найден')
        project_id = res[0][0]

        # найдём/проверим скилл
        res = self.__select_data(
            'SELECT skill_id FROM skills WHERE skill_name = ?',
            (skill,)
        )
        if not res:
            raise ValueError(f'Скилл "{skill}" не найден в справочнике skills')
        skill_id = res[0][0]

        self.__executeone('INSERT OR IGNORE INTO project_skills (project_id, skill_id) VALUES (?, ?)',
                          (project_id, skill_id))

    def get_statuses(self):
        return self.__select_data('SELECT status_name FROM status')

    def get_status_id(self, status_name):
        res = self.__select_data('SELECT status_id FROM status WHERE status_name = ?', (status_name,))
        return res[0][0] if res else None

    def get_projects(self, user_id):
        return self.__select_data('SELECT * FROM projects WHERE user_id = ?', (user_id,))

    def get_project_id(self, project_name, user_id):
        res = self.__select_data(
            'SELECT project_id FROM projects WHERE project_name = ? AND user_id = ?',
            (project_name, user_id)
        )
        if not res:
            raise ValueError(f'Проект "{project_name}" пользователя {user_id} не найден')
        return res[0][0]

    def get_skills(self):
        return self.__select_data('SELECT * FROM skills')

    def get_project_skills(self, project_name):
        res = self.__select_data('''
            SELECT s.skill_name
            FROM projects p
            JOIN project_skills ps ON p.project_id = ps.project_id
            JOIN skills s         ON s.skill_id   = ps.skill_id
            WHERE p.project_name = ?
            ORDER BY s.skill_name
        ''', (project_name,))
        return ', '.join(x[0] for x in res)

    def get_project_info(self, user_id, project_name):
        sql = '''
            SELECT p.project_name, p.description, p.url, s.status_name
            FROM projects p
            JOIN status s ON s.status_id = p.status_id
            WHERE p.project_name = ? AND p.user_id = ?
        '''
        return self.__select_data(sql, (project_name, user_id))

    def update_projects(self, param, data_tuple):
        """
        Безопасное обновление одной колонки.
        param: имя разрешённой колонки
        data_tuple: (new_value, project_name, user_id)
        """
        allowed = {'project_name', 'description', 'url', 'status_id'}
        if param not in allowed:
            raise ValueError(f'Обновление колонки "{param}" запрещено')
        sql = f'UPDATE projects SET {param} = ? WHERE project_name = ? AND user_id = ?'
        self.__executeone(sql, data_tuple)

    def delete_project(self, user_id, project_id):
        # Благодаря ON DELETE CASCADE из project_skills записи удалятся автоматически
        self.__executeone('DELETE FROM projects WHERE user_id = ? AND project_id = ?',
                          (user_id, project_id))

    def delete_skill(self, project_id, skill_id):
        # Удаляем связь, а не сам справочный скилл
        self.__executeone('DELETE FROM project_skills WHERE project_id = ? AND skill_id = ?',
                          (project_id, skill_id))


if __name__ == '__main__':
    manager = DB_Manager(DATABASE)
    manager.create_tables()
    manager.default_insert()
