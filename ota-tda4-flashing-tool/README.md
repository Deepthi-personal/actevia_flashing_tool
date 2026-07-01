# Ota Tda4 Flashing Tool

This template provides a complete starting point for a standard development repository at Aptiv.

## Features
- Interactive setup script (`scripts/setup-repository.sh`)
- CI/CD workflow template (see `.github/workflows/ci-cd.yml.disabled`)
- LFS configuration (`.gitattributes`)
- Code ownership configuration (`.github/CODEOWNERS`)
- Security and compliance best practices

## Usage
1. Click "Use this template" on GitHub to create a new repository from this template.
2. Clone your new repository locally:
   ```bash
   git clone https://github.com/aptiv/your-new-repo.git
   cd your-new-repo
   ```
3. Run the setup script:
   ```bash
   ./scripts/setup-repository.sh
   ```
4. Follow the prompts to select your primary language and configure your project.
5. Review and customize `.github/CODEOWNERS` and `.gitattributes` as needed.
6. Enable CI/CD by renaming `.github/workflows/ci-cd.yml.disabled` to `ci-cd.yml`.
7. Commit and push your changes.

## Structure
```
standard-repo/
├── .github/
│   ├── CODEOWNERS
│   └── workflows/
│       └── ci-cd.yml.disabled
├── scripts/
│   └── setup-repository.sh
├── .gitattributes
├── .gitignore
├── README.md
└── [language-specific files]
```

## Notes
- Update team names in CODEOWNERS to match your organization.
- Configure repository secrets as needed for CI/CD.
