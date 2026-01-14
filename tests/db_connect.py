import os
import pymysql

user = os.environ.get('MYSQL_USER') or 'root'
pw = os.environ.get('MYSQL_PASSWORD') or 's3cret'
host = os.environ.get('MYSQL_HOST') or '127.0.0.1'
db = os.environ.get('MYSQL_DB') or 'comsho'

conn = pymysql.connect(host=host, user=user, password=pw, db=db)
print('connected OK')
conn.close()