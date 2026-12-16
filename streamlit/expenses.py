import streamlit as st
import pandas as pd
import psycopg2 # sqlite3
import os
import subprocess
import sys

#db_path = os.path.join(os.path.dirname(__file__), '..', 'google_api', 'expenses.db')

st.set_page_config(layout='wide')

st.title('Expenses')

pg_conn = psycopg2.connect(
    host=os.environ.get('PGHOST'),
    port=os.environ.get('PGPORT', 5432),
    dbname=os.environ.get('PGDATABASE', 'expenses'),
    user=os.environ.get('PGUSER'),
    password=os.environ.get('PGPASSWORD'),
)

with pg_conn as conn:
    df = pd.read_sql('SELECT date_start, hashtag, summary, amount, url FROM tbl_expenses', conn)

if df.empty:
    st.info('No data found.')
    st.stop()

df['date_start'] = pd.to_datetime(df['date_start'])
df['year'] = df['date_start'].dt.year
df['month'] = df['date_start'].dt.month

years = sorted(df['year'].unique(), reverse=True)
selected_year = st.sidebar.selectbox('Year', years)

# st.rerun() discards anything drawn in the current run, so show the message on the next one
if st.session_state.pop('sync_ok', False):
    st.sidebar.success('Sync complete')

if st.sidebar.button('Sync'):
    google_api_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'google_api')
    script = os.path.join(google_api_dir, 'expenses.py')
    # use google_api's own venv (has the Google client libs); 'python' isn't on PATH under systemd
    venv_python = os.path.join(google_api_dir, '.venv', 'Scripts' if os.name == 'nt' else 'bin', 'python')
    python = venv_python if os.path.exists(venv_python) or os.path.exists(venv_python + '.exe') else sys.executable
    result = subprocess.run([python, script], capture_output=True, text=True)
    if result.returncode == 0:
        st.session_state['sync_ok'] = True
        st.rerun()
    else:
        st.sidebar.error(result.stderr or 'Sync failed')

filtered = df[df['year'] == selected_year]

pivot = (
    filtered.groupby(['hashtag', 'month'])['amount']
    .sum()
    .unstack(level='month')
    .fillna(0)
)

month_names = {1:'Jan',2:'Feb',3:'Mar',4:'Apr',5:'May',6:'Jun',
               7:'Jul',8:'Aug',9:'Sep',10:'Oct',11:'Nov',12:'Dec'}
month_num = {v: k for k, v in month_names.items()}
pivot.columns = [month_names[m] for m in pivot.columns]
pivot.index.name = None
pivot = pivot.sort_index()
pivot['Total'] = pivot.sum(axis=1)
# average over the months elapsed so far in the year (up to the latest month with data)
pivot['Avg'] = pivot['Total'] / filtered['month'].max()

# Income is excluded from the totals and shown at the bottom
is_income = pivot.index.str.lstrip('#').str.lower() == 'income'
income_rows = pivot[is_income]
pivot = pivot[~is_income]

totals_row = pivot.sum(axis=0).rename('Total')
pivot = pd.concat([pivot, totals_row.to_frame().T, income_rows])

row_height = 35
header_height = 38
height = header_height + row_height * len(pivot) + 3

col_config = {col: st.column_config.NumberColumn(format="%d", width=60) for col in pivot.columns}
col_config['Total'] = st.column_config.NumberColumn(format="%d", width=70)
col_config['Avg'] = st.column_config.NumberColumn(format="%d", width=55)

bold = 'font-weight: bold'
styled = (
    pivot.style
    .apply(lambda r: [bold] * len(r) if r.name == 'Total' else [''] * len(r), axis=1)
    .set_properties(subset=['Total'], **{'font-weight': 'bold'})
)

col_table, col_detail = st.columns([4, 1])

with col_table:
    event = st.dataframe(
        styled,
        use_container_width=True,
        height=height,
        column_config=col_config,
        on_select="rerun",
        selection_mode="single-cell",
    )

with col_detail:
    sel = event.selection
    cells = sel.get("cells", []) if isinstance(sel, dict) else getattr(sel, "cells", [])
    if cells:
        hashtag = pivot.index[cells[0][0]]
        month_col = cells[0][1]
        if hashtag == 'Total' or month_col in ('Total', 'Avg'):
            st.info('No details for totals.')
        elif month_col not in month_num:
            st.info('No details available.')
        else:
            items = filtered[
                (filtered['hashtag'] == hashtag) &
                (filtered['month'] == month_num[month_col])
            ].sort_values('date_start')
            st.subheader(f"{hashtag} · {month_col}")
            if items.empty:
                st.write('No expenses.')
            else:
                for _, row in items.iterrows():
                    st.markdown(f"[**{row['date_start'].strftime('%d')}** {row['summary']} — {row['amount']:,.0f}]({row['url']})")
    else:
        st.caption('Click a cell to see details.')

