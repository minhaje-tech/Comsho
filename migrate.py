import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import create_engine, MetaData
from sqlalchemy.orm import sessionmaker

# SQLite database
sqlite_uri = 'sqlite:////Users/farsana/Projects/Minhaj/CompanyShortlisting/app.db'

# MySQL database
mysql_user = os.environ.get('MYSQL_USER', 'root')
mysql_password = os.environ.get('MYSQL_PASSWORD', '')
mysql_host = os.environ.get('MYSQL_HOST', 'localhost')
mysql_db = os.environ.get('MYSQL_DB', 'comsho')
mysql_uri = f'mysql+pymysql://{mysql_user}:{mysql_password}@{mysql_host}/{mysql_db}'

# Create engines
sqlite_engine = create_engine(sqlite_uri)
mysql_engine = create_engine(mysql_uri)

# Create sessions
SQLiteSession = sessionmaker(bind=sqlite_engine)
MySQLSession = sessionmaker(bind=mysql_engine)

sqlite_session = SQLiteSession()
mysql_session = MySQLSession()

# Get metadata
sqlite_meta = MetaData()
sqlite_meta.reflect(bind=sqlite_engine)

mysql_meta = MetaData()
mysql_meta.reflect(bind=mysql_engine)

# Tables to migrate
tables = ['user', 'company', 'skill', 'company_skill', 'review']

for table_name in tables:
    if table_name in sqlite_meta.tables:
        sqlite_table = sqlite_meta.tables[table_name]
        mysql_table = mysql_meta.tables[table_name]
        
        # Select all data from SQLite
        result = sqlite_session.execute(sqlite_table.select())
        rows = result.fetchall()
        
        # Insert into MySQL
        if rows:
            mysql_session.execute(mysql_table.insert(), [dict(row) for row in rows])
            mysql_session.commit()
            print(f'Migrated {len(rows)} rows from {table_name}')

sqlite_session.close()
mysql_session.close()

print('Migration completed')