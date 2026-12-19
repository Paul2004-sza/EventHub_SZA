# Submission guide (Task 1 & Task 5)

## 1. Push to a public GitHub repository
The zip already contains a local Git repository with one commit per lab task.

```bash
# (optional) put your own name on the commits
git config user.name  "Your Name"
git config user.email "you@example.com"
git rebase -r --root --exec "git commit --amend --reset-author --no-edit"

# create an EMPTY public repo on github.com (no README), then:
git remote add origin https://github.com/<your-username>/eventhub-backend.git
git branch -M main
git push -u origin main
```

## 2. Run the Postman collection
1. `python manage.py migrate && python manage.py seed_demo_data && python manage.py runserver`
2. Postman → **Import** → `postman/EventHub_API_Tests.postman_collection.json`
3. Collection → **Run** → run all 42 requests in order (all assertions should be green; it can be re-run any time).
4. Take screenshots of the Runner summary and of individual requests showing status codes
   **200, 201, 204, 400, 404** (also 401/403/409 are covered).

The file to submit is already named `EventHub_API_Tests.postman_collection.json`.

## 3. PDF report `<StudentID>_midterm_practical.pdf`
Include screenshots of: `accounts/models.py`, `events/models.py`, `events/serializers.py`, `events/views.py`,
`events/urls.py` (plus `events/querysets.py` for Task 3), and the Postman test executions.
Also useful: the output of `python manage.py test`, the Swagger page (`/api/docs/`), and the GitHub commit history.
