# Editing IIMT Safely

1. Open this repository folder in VS Code using **File → Open Folder**.
2. Make a backup using the IIMT backup page and store it securely **outside GitHub**.
3. Stop the running server using **Ctrl+C**.
4. Create a Git branch for the change (optional, recommended): `git switch -c my-change`.
5. Edit `app.py` or the files in `templates/` and `static/`.
6. For asset field changes, update the database schema **and** migrations, form display, validation, import/export handling and relevant reports.
7. Run ` .\.venv\Scripts\python.exe -m unittest discover -s tests -v ` on Windows.
8. Start using `start.bat` and test on a **test asset** before using production records.
9. Commit only source/documentation files. Verify with `git status` that no real company data is staged.

### Correct asset assignment process

Create an employee and an **Available** asset. Open the asset details, then choose **Assign asset** and specify employee and issue date. To reassign, record a return first, then create a new assignment. Do not set status to **Assigned** from the general asset edit form or import, because doing so would bypass the history.
