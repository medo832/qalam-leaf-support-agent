"""One-time script: log in with the demo Gmail account and print the tokens for .env.

Run from the project root:
    uv run python scripts/get_refresh_token.py
"""

from google_auth_oauthlib.flow import InstalledAppFlow

# Permission to read, label and send mail (but not to delete it permanently)
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]


def main() -> None:
    # credentials.json = the Desktop app client you downloaded from Google Cloud
    flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)

    # Opens the browser for login. port=0 lets Windows pick any free port.
    # access_type="offline" asks for a refresh token,
    # prompt="consent" makes Google send one every time you run this.
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")

    print("\nCopy these three lines into .env:\n")
    print(f"GOOGLE_CLIENT_ID={creds.client_id}")
    print(f"GOOGLE_CLIENT_SECRET={creds.client_secret}")
    print(f"GOOGLE_REFRESH_TOKEN={creds.refresh_token}")


if __name__ == "__main__":
    main()
