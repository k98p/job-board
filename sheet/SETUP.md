# Connect the Google Sheet

1. Create a blank sheet at https://sheets.new and name it, for example, "Job board".
2. Open **Extensions > Apps Script**. Delete what's there, paste all of `sheet/Code.gs`, and save.
3. Pick `setup` in the function list and press **Run**. Google asks you to allow your own script: choose your account and allow it. If it warns the app isn't verified, choose **Advanced**, then the link to continue.
4. Copy the `SHEET_KEY` value from the log at the bottom.
5. Press **Deploy > New deployment**, choose type **Web app**, set **Execute as: Me** and **Who has access: Anyone**, then press **Deploy**. Copy the web app URL. "Anyone" lets GitHub reach the script; without the key it refuses, and your sheet itself stays private.
6. In this repository open **Settings > Secrets and variables > Actions** and add two repository secrets: `SHEET_URL` (the web app URL) and `SHEET_KEY`.
7. Open **Actions > Update job board > Run workflow**. The sheet fills in about a minute.

Treat the key like a password. If you edit the script later, use **Deploy > Manage deployments > Edit > New version** so the URL stays the same.
