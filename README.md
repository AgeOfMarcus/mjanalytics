# [mjanalytics](https://analytics.marcusj.org)

Dupl analytics. Originally created by [Marcus Weinberger](https://replit.com/@MarcusWeinberger) and [Rafi Asmoucha](https://replit.com/@rafrafraf) on Replit. 

It has been moved to Vercel, now. 

## Database setup

The API stores analytics data in Google Cloud Firestore. Enable Firestore in
Native mode for the Google Cloud project associated with the service account,
then set the Vercel environment variable `CREDS` to the base64-encoded JSON
contents of that service-account key. The account needs permission to read and
write Firestore data. If `CREDS` is unset, Firebase Admin uses Application
Default Credentials.

Each domain is stored in `domains/{domain}`, with its hits in the
`domains/{domain}/hits` subcollection. Existing data in the previous SQL
database is not copied automatically.

To copy the old SQL data, install the migration dependencies and run the
standalone script with `DB_URI` set to the old SQLAlchemy database URL and
`CREDS` set as above:

```shell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt -r migration-requirements.txt
.venv\Scripts\python migrate_sql_to_firestore.py
```

The migration uses SQL hit IDs as Firestore document IDs, so rerunning it
updates the same migrated records instead of creating duplicates. It does not
delete or modify data in the SQL database. Rows with an empty domain are
skipped and counted in the completion summary because they cannot be assigned
to a Firestore domain document.

## Add mjanalytics to your website

Simply include the analytics script in your website, and it will start gathering data. 

```html
<script defer src='https://analytics.marcusj.org/analytics.js'></script>
```

If you would like the number of views to be displayed, you can do so like this:

```html
<!-- views will be displayed on element with ID 'duplanalytics' -->
<div id="duplanalytics"></div>
<!-- adding the 'show' param will enable this feature -->
<script defer show src='https://analytics.marcusj.org/analytics.js'></script>
```