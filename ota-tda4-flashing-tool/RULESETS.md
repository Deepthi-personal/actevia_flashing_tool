# Repository Rulesets Documentation

**Repository**: GPO/ota-tda4-flashing-tool
**Generated**: 2026-05-13 11:35:56 UTC
**Total Rulesets**: 6

This document contains comprehensive information about all repository
rulesets configured for this repository.

---

## 1. Deletions/transfers restriction

### Basic Information

- **Name**: Deletions/transfers restriction
- **ID**: 98742
- **Source Type**: Enterprise
- **Enforcement**: active
- **Target**: repository
- **Created**: 2025-10-06T18:23:41.379Z
- **Last Updated**: 2025-10-06T18:23:41.379Z

### Rules Applied

**1. Repository Transfer**
- **Type**: `repository_transfer`

**2. Repository Delete**
- **Type**: `repository_delete`

### Bypass Actors

*No bypass actors configured.*

---

## 2. Visibility Restriction

### Basic Information

- **Name**: Visibility Restriction
- **ID**: 78527
- **Source Type**: Enterprise
- **Enforcement**: active
- **Target**: repository
- **Created**: 2025-09-18T15:34:02.824Z
- **Last Updated**: 2025-10-31T14:50:09.827Z

### Rules Applied

**1. Repository Visibility**
- **Type**: `repository_visibility`
- **Internal**: False
- **Private**: True

### Bypass Actors

*No bypass actors configured.*

---

## 3. Organization-Level Governance Ruleset - Branch

### Basic Information

- **Name**: Organization-Level Governance Ruleset - Branch
- **ID**: 822687
- **Source Type**: Organization
- **Enforcement**: active
- **Target**: branch
- **Created**: 2026-04-15T10:27:31.506Z
- **Last Updated**: 2026-04-17T09:38:52.752Z

### Targeting Conditions

**Branch Name Patterns:**
- **Include**: `~DEFAULT_BRANCH`, `refs/heads/main`, `refs/heads/includes/**`

### Rules Applied

**1. Deletion**
- **Type**: `deletion`

**2. Non Fast Forward**
- **Type**: `non_fast_forward`

**3. Pull Request**
- **Type**: `pull_request`
- **Required Approving Reviews**: 1
- **Dismiss Stale Reviews**: No
- **Require Code Owner Reviews**: Yes
- **Required Review Thread Resolution**: No
- **Required Last Push Approval**: Yes

### Bypass Actors

*The following users, teams, or apps can bypass this ruleset:*

- **RepositoryRole-11** (RepositoryRole)
- **Integration-11407** (Integration)

---

## 4. Organization-Level Governance Ruleset - Tags

### Basic Information

- **Name**: Organization-Level Governance Ruleset - Tags
- **ID**: 822692
- **Source Type**: Organization
- **Enforcement**: active
- **Target**: tag
- **Created**: 2026-04-15T10:27:31.993Z
- **Last Updated**: 2026-04-15T10:27:32.081Z

### Targeting Conditions

**Tag Name Patterns:**
- **Include**: `~ALL`

### Rules Applied

**1. Deletion**
- **Type**: `deletion`

**2. Non Fast Forward**
- **Type**: `non_fast_forward`

**3. Creation**
- **Type**: `creation`

**4. Update**
- **Type**: `update`

### Bypass Actors

*The following users, teams, or apps can bypass this ruleset:*

- **RepositoryRole-11** (RepositoryRole)
- **RepositoryRole-21** (RepositoryRole)
- **Integration-11407** (Integration)

---

## 5. Repo-Level Standard Governance Ruleset - Branch

### Basic Information

- **Name**: Repo-Level Standard Governance Ruleset - Branch
- **ID**: 973427
- **Source Type**: Repository
- **Enforcement**: active
- **Target**: branch
- **Created**: 2026-05-13T11:35:54.021Z
- **Last Updated**: 2026-05-13T11:35:54.053Z

### Targeting Conditions

**Branch Name Patterns:**
- **Include**: `refs/heads/main`, `refs/heads/release/*`

### Rules Applied

**1. Deletion**
- **Type**: `deletion`

**2. Non Fast Forward**
- **Type**: `non_fast_forward`

**3. Pull Request**
- **Type**: `pull_request`
- **Required Approving Reviews**: 1
- **Dismiss Stale Reviews**: Yes
- **Require Code Owner Reviews**: Yes
- **Required Review Thread Resolution**: No
- **Required Last Push Approval**: Yes

**4. Required Status Checks**
- **Type**: `required_status_checks`
- **Required Contexts**: 
  - `pr-validation / pr-validation`
  - `validate / validate-all`
- **Strict**: No (requires branches to be up to date before merging)

### Bypass Actors

*The following users, teams, or apps can bypass this ruleset:*

- **OrganizationAdmin-None** (OrganizationAdmin)

---

## 6. Repo-Level Standard Governance Ruleset - Tags

### Basic Information

- **Name**: Repo-Level Standard Governance Ruleset - Tags
- **ID**: 973432
- **Source Type**: Repository
- **Enforcement**: active
- **Target**: tag
- **Created**: 2026-05-13T11:35:54.442Z
- **Last Updated**: 2026-05-13T11:35:54.511Z

### Targeting Conditions

**Tag Name Patterns:**
- **Include**: `~ALL`

### Rules Applied

**1. Deletion**
- **Type**: `deletion`

**2. Non Fast Forward**
- **Type**: `non_fast_forward`

**3. Creation**
- **Type**: `creation`

**4. Update**
- **Type**: `update`

### Bypass Actors

*The following users, teams, or apps can bypass this ruleset:*

- **OrganizationAdmin-None** (OrganizationAdmin)
- **RepositoryRole-21** (RepositoryRole)
- **Integration-11407** (Integration)

---

