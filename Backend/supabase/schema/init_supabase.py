import os, psycopg2

os.environ['DATABASE_URL'] = 'postgresql://postgres.clszzaglvikarkrqlxll:SudhishRithvik%402006@aws-0-ap-northeast-1.pooler.supabase.com:5432/postgres?sslmode=require'
conn = psycopg2.connect(os.environ['DATABASE_URL'])
cur = conn.cursor()

with open('supabase_schema.sql') as f:
    cur.execute(f.read())
conn.commit()

cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public'")
tables = [r[0] for r in cur.fetchall()]
print('Tables in Supabase:', tables)
conn.close()
