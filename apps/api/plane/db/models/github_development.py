# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""GitHub App installations linked to a workspace and the development links they produce.

A workspace admin installs the instance GitHub App (created from God Mode) on a GitHub account; the
installation is linked to exactly one workspace. Webhooks from that installation are scanned for work
item keys (``PROJ-12``) and every branch, commit and pull request mentioning one becomes an
``IssueDevelopmentLink`` on the work item ("Development" panel). See ``plane.utils.github_development``.

The legacy ``Integration`` / ``GithubRepository*`` models in ``plane.db.models.integration`` are unused
and unrelated.
"""

# Django imports
from django.conf import settings
from django.db import models

# Module imports
from .base import BaseModel
from .project import ProjectBaseModel


class WorkspaceGitHubInstallation(BaseModel):
    ACCOUNT_TYPE_USER = "User"
    ACCOUNT_TYPE_ORGANIZATION = "Organization"
    ACCOUNT_TYPE_CHOICES = ((ACCOUNT_TYPE_USER, "User"), (ACCOUNT_TYPE_ORGANIZATION, "Organization"))

    SELECTION_ALL = "all"
    SELECTION_SELECTED = "selected"
    SELECTION_CHOICES = ((SELECTION_ALL, "All"), (SELECTION_SELECTED, "Selected"))

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="github_installations")
    installation_id = models.BigIntegerField()
    account_login = models.CharField(max_length=255)
    account_type = models.CharField(max_length=32, choices=ACCOUNT_TYPE_CHOICES, default=ACCOUNT_TYPE_USER)
    account_avatar_url = models.TextField(blank=True, default="")
    repository_selection = models.CharField(max_length=16, choices=SELECTION_CHOICES, default=SELECTION_SELECTED)
    suspended_at = models.DateTimeField(null=True, blank=True)
    installed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="github_installations",
    )

    class Meta:
        unique_together = ["installation_id", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["installation_id"],
                condition=models.Q(deleted_at__isnull=True),
                name="workspace_github_installation_unique_id_when_deleted_at_null",
            )
        ]
        verbose_name = "Workspace GitHub Installation"
        verbose_name_plural = "Workspace GitHub Installations"
        db_table = "workspace_github_installations"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.account_login} ({self.installation_id}) <{self.workspace_id}>"

    @property
    def manage_url(self):
        if self.account_type == self.ACCOUNT_TYPE_ORGANIZATION:
            return (
                f"https://github.com/organizations/{self.account_login}/settings/installations/{self.installation_id}"
            )
        return f"https://github.com/settings/installations/{self.installation_id}"


class WorkspaceGitHubRepository(BaseModel):
    installation = models.ForeignKey(
        "db.WorkspaceGitHubInstallation", on_delete=models.CASCADE, related_name="repositories"
    )
    repository_id = models.BigIntegerField()
    full_name = models.CharField(max_length=255)
    html_url = models.TextField(blank=True, default="")
    private = models.BooleanField(default=False)

    class Meta:
        unique_together = ["installation", "repository_id", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["installation", "repository_id"],
                condition=models.Q(deleted_at__isnull=True),
                name="workspace_github_repository_unique_id_when_deleted_at_null",
            )
        ]
        verbose_name = "Workspace GitHub Repository"
        verbose_name_plural = "Workspace GitHub Repositories"
        db_table = "workspace_github_repositories"
        ordering = ("full_name",)

    def __str__(self):
        return f"{self.full_name} <{self.installation_id}>"


class IssueDevelopmentLink(ProjectBaseModel):
    """A branch, commit or pull request that mentions the work item's key."""

    KIND_BRANCH = "branch"
    KIND_COMMIT = "commit"
    KIND_PULL_REQUEST = "pull_request"
    KIND_CHOICES = ((KIND_BRANCH, "Branch"), (KIND_COMMIT, "Commit"), (KIND_PULL_REQUEST, "Pull request"))

    # pull requests
    STATE_OPEN = "open"
    STATE_DRAFT = "draft"
    STATE_MERGED = "merged"
    STATE_CLOSED = "closed"
    # branches
    STATE_ACTIVE = "active"
    STATE_DELETED = "deleted"
    STATE_CHOICES = (
        (STATE_OPEN, "Open"),
        (STATE_DRAFT, "Draft"),
        (STATE_MERGED, "Merged"),
        (STATE_CLOSED, "Closed"),
        (STATE_ACTIVE, "Active"),
        (STATE_DELETED, "Deleted"),
    )

    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="development_links")
    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    repository = models.ForeignKey(
        "db.WorkspaceGitHubRepository",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="development_links",
    )
    repository_full_name = models.CharField(max_length=255)
    # branch name, commit sha or pull request number
    external_id = models.CharField(max_length=255)
    url = models.TextField(blank=True, default="")
    # branch name, first line of the commit message or pull request title
    title = models.CharField(max_length=512, blank=True, default="")
    # empty for commits
    state = models.CharField(max_length=16, choices=STATE_CHOICES, blank=True, default="")
    author_login = models.CharField(max_length=255, blank=True, default="")
    author_avatar_url = models.TextField(blank=True, default="")
    occurred_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        unique_together = ["issue", "kind", "repository_full_name", "external_id", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["issue", "kind", "repository_full_name", "external_id"],
                condition=models.Q(deleted_at__isnull=True),
                name="issue_development_link_unique_when_deleted_at_null",
            )
        ]
        indexes = [
            models.Index(fields=["issue", "kind"], name="issue_dev_link_issue_kind_idx"),
            models.Index(
                fields=["workspace", "kind", "repository_full_name", "external_id"],
                name="issue_dev_link_ref_idx",
            ),
        ]
        verbose_name = "Issue Development Link"
        verbose_name_plural = "Issue Development Links"
        db_table = "issue_development_links"
        ordering = ("-occurred_at", "-created_at")

    def __str__(self):
        return f"{self.kind} {self.repository_full_name}#{self.external_id} <{self.issue_id}>"
