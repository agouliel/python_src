# https://github.com/googleworkspace/python-samples/tree/master/calendar/quickstart
# https://developers.google.com/calendar/api/quickstart/python
# https://developers.google.com/workspace/guides/create-credentials
# https://console.cloud.google.com/apis/credentials?project=agouliel-calendar
# open the above link, click CREATE CREDENTIALS, choose OAuth, and download JSON
# put this JSON into .venv/cred.json (to not get committed) and delete .venv/token.json

# 6/12/2026: this google app has been published, so the token does not expire

# pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib

from __future__ import print_function
import os.path
import sys
from googleapiclient.discovery import build
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials

# If modifying these scopes, delete the file token.json.
SCOPES = ['https://www.googleapis.com/auth/calendar.readonly']

base_dir = os.path.dirname(os.path.abspath(__file__))
token_file = os.path.join(base_dir, '.venv', 'token.json')
cred_file = os.path.join(base_dir, '.venv', 'cred.json')
creds = None
refresh_error = None

# The file token.json stores the user's access and refresh tokens, and is
# created automatically when the authorization flow completes for the first time.
if os.path.exists(token_file):
  creds = Credentials.from_authorized_user_file(token_file, SCOPES)

# If there are no (valid) credentials available, let the user log in.
if not creds or not creds.valid:
  if creds and creds.expired and creds.refresh_token:
    try:
      creds.refresh(Request())
    except RefreshError as e:
      creds = None
      refresh_error = e

  if not creds:
    # Interactive login needs a browser; fail fast when unattended (cron, VPS)
    if not sys.stdin.isatty():
      sys.exit(f'Google credentials missing or expired ({refresh_error or "no token"}). '
               f'Re-authorize on a machine with a browser and copy {token_file} here.')
    flow = InstalledAppFlow.from_client_secrets_file(cred_file, SCOPES)
    creds = flow.run_local_server(port=0)

  # Save the credentials for the next run
  with open(token_file, 'w') as token:
    token.write(creds.to_json())

service = build('calendar', 'v3', credentials=creds)
