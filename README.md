# Car Rental System
## Git Workflow & Contribution Guidelines

### 1. Clone the Repository

Clone the project for the first time:

```bash
git clone https://github.com/alim9hamed/car-rental-odoo.git
cd car-rental-odoo
git checkout develop
git pull origin develop
```

### 2. Create a Feature Branch

Every developer must create a separate branch for each Jira task.

Before creating a branch, make sure your local `develop` branch is up to date:

```bash
git checkout develop
git pull origin develop
```

Create your feature branch using this naming convention:

```bash
git checkout -b feature/CRM-12-customer-model
```

**Branch Naming Convention:**

```text
feature/<JIRA-ID>-<short-description>
```

Examples:
- `feature/CRM-12-customer-model`
- `feature/CRM-15-booking-model`
- `feature/CRM-20-vehicle-views`

### 3. Commit Your Changes

Before committing, review your changes:

```bash
git status
git diff
```

Stage your changes:

```bash
git add <files>
```

#### Commit Message Convention

Every commit message must include a **type**, **scope**, **Jira task ID**, and a short description.

**Format:**

```text
<type>(<scope>): [JIRA-ID] <description>
```

**Types:**

| Type | Usage |
|---|---|
| `feat` | Adding a new feature |
| `fix` | Fixing a bug |
| `refactor` | Refactoring code without changing behavior |
| `docs` | Documentation changes |
| `test` | Adding or updating tests |
| `style` | Formatting changes |
| `chore` | Maintenance or configuration tasks |

**Scope:**

The scope identifies the module or component affected by the commit.

Examples:
- `car`
- `contract`
- `payment`
- `maintenance`
- `security`
- `views`
- `reports`

**Commit Examples:**

```bash
git commit -m "feat(cat): [CRM-12] add rental car fields"
```

```bash
git commit -m "feat(contract): [CRM-15] add contract model"
```

```bash
git commit -m "refactor(contract): [CRM-25] improve contract validation"
```

```bash
git commit -m "docs(readme): [CRM-30] update project documentation"
```

**Important Rules:**
- Always include a scope.
- Always reference the Jira task ID.
- Use lowercase for type, scope, and description.
- Keep the description short and meaningful.
- Use the present tense, such as `add`, `fix`, or `update`.

### 4. Push Your Feature Branch

Push your branch to GitHub:

```bash
git push -u origin feature/CRM-12-customer-model
```

### 5. Create a Pull Request (PR)

After pushing your changes:

1. Open the repository on GitHub.
2. Create a new Pull Request.
3. Set the base branch to `develop`.
4. Set the compare branch to your feature branch.
5. Add a clear PR title referencing the Jira task.
6. Describe what you implemented and how you tested it.
7. Assign the Code Reviewer.

**PR Naming Convention:**

```text
[JIRA-ID] Short description
```

Example:

```text
[CRM-12] Implement rental customer model
```

### 6. Pull Request Review Rules

Before merging, the PR must:

- Have at least one approval from the assigned Code Reviewer.
- Pass the required tests.
- Have no unresolved merge conflicts.
- Follow the project's coding standards.
- Be linked to its Jira task.

Only the authorized reviewer or maintainer should merge the PR into `develop`.

### 7. Update Your Feature Branch

If `develop` receives new changes while you are working:

```bash
git checkout develop
git pull origin develop

git checkout feature/CRM-12-customer-model
git merge develop

git push origin feature/CRM-12-customer-model
```

Resolve any conflicts and test your changes before updating the PR.

### 8. After PR Merge

Once your PR is merged:

```bash
git checkout develop
git pull origin develop
git branch -d feature/CRM-12-customer-model
```

### 9. Team Rules

- Never push directly to `main`.
- Never push directly to `develop`; use Pull Requests.
- Never work directly on another developer's feature branch without coordination.
- Create one feature branch for each Jira task.
- Keep commits small and meaningful.
- Always include the commit scope and Jira task ID.
- Pull the latest `develop` before starting a new task.
- Test your changes before creating a PR.
- Do not merge your own PR unless explicitly authorized.

### Golden Rule

**One Jira Task = One Feature Branch = One Pull Request**

Every developer is responsible for keeping their branch clean, following the commit convention, and submitting reviewable Pull Requests.

## Project Structure

```text
car_rental/
├── __init__.py
├── __manifest__.py
├── models/
│   ├── __init__.py
│   ├── car.py
│   ├── res_partner.py
│   ├── contract.py
│   ├── document.py
│   ├── maintenance.py
│   ├── payment.py
│   └── payment_method.py
├── controllers/
│   ├── __init__.py
│   └── controllers.py
├── security/
│   ├── ir.model.access.csv          
│   └── security.xml                 
├── data/
│   ├── car_sequence.xml
│   ├── contract_sequence.xml
│   ├── maintenance_sequence.xml
│   └── payment_sequence.xml
├── views/
│   ├── car_views.xml
│   ├── contract_views.xml
│   ├── customer_document_views.xml
│   ├── maintenance_views.xml
│   ├── menu.xml
│   ├── payment_method_views.xml
│   ├── payment_views.xml
│   ├── res_partner_views.xml
│   └── templates.xml
├── wizard/
│   ├── __init__.py
│   └── car_wizard.py
├── reports/
│   └── contract_report.xml
└── demo/
    └── demo.xml
```

## Car Rental Access Groups

- Each model and wizard has separate **User** and **Manager** groups; the Manager group inherits that model's User group.
- **Car Rental Agent** grants the User groups across rental models and wizards. Users can read, create, and edit records, but cannot delete them.
- **Rental Manager** inherits the agent role and the Manager groups across rental models and wizards.
- The replacement wizard User group has no access; only managers can use that wizard.
- Agents see only their assigned rental contracts, payments, rental vehicles, maintenance records, and rental tenants. Managers can see all of these records.
- Existing records without an assigned Rental Agent remain visible to managers until they are assigned.

Payment and allocation-history deletion safeguards in the model remain in force even when a Manager group grants unlink access.
