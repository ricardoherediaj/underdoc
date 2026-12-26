"""Local build processing tool implementation."""

import asyncio
import logging
import uuid
from pathlib import Path
from typing import Any, Dict

from sqlalchemy import delete

from ..app.local_build_handler import read_local_build
from ..config.settings import settings
from ..db.models import Article, GitHubIngest
from ..db.session import get_async_session_factory

logger = logging.getLogger(__name__)


def resolve_repo_path(repo_path: str) -> Path:
    """Return the repository folder if the server's owner allowed reading it."""
    if settings.local_build_root is None:
        raise ValueError("Reading local repositories is off. Set LOCAL_BUILD_ROOT to the folder that holds them.")
    # resolve() follows links and "..", so neither can point outside the root.
    path = Path(repo_path).expanduser().resolve()
    if not path.is_relative_to(settings.local_build_root.expanduser().resolve()):
        raise ValueError("The repository is outside LOCAL_BUILD_ROOT.")
    return path


async def process_local_build_tool(article_guideline_id: str, repo_path: str) -> Dict[str, Any]:
    """
    Save a local repository's own account of its build as a code source of the article.

    Args:
        article_guideline_id: UUID of the article guideline in the database
        repo_path: Path to the root folder of a git repository inside LOCAL_BUILD_ROOT

    Returns:
        Dict with status, repository name, and counts of saved and left out excerpts
    """
    logger.debug(f"Processing local build for article guideline ID: {article_guideline_id}")

    # Convert string to UUID
    try:
        article_uuid = uuid.UUID(article_guideline_id)
    except ValueError as e:
        msg = f"Invalid article guideline ID format: {article_guideline_id}"
        logger.error(msg, exc_info=True)
        raise ValueError(msg) from e

    build = await asyncio.to_thread(read_local_build, resolve_repo_path(repo_path))
    source_name = f"local build: {build.name}"

    session_factory = await get_async_session_factory()
    async with session_factory() as session:
        article = await session.get(Article, article_uuid)

        if not article:
            msg = f"Article with ID '{article_guideline_id}' not found in database"
            logger.error(msg)
            raise ValueError(msg)

        try:
            # A repository changes between runs, so a new read replaces the old one.
            await session.execute(
                delete(GitHubIngest).where(GitHubIngest.article_guideline_id == article_uuid, GitHubIngest.github_url == source_name)
            )
            session.add(
                GitHubIngest(
                    user_id=article.user_id,
                    article_guideline_id=article_uuid,
                    github_url=source_name,
                    gitingest_result=build.markdown,
                )
            )
            await session.commit()
        except Exception as e:
            msg = f"Error saving local build to database: {e}"
            logger.error(msg, exc_info=True)
            await session.rollback()
            raise ValueError(msg) from e

    return {
        "status": "success",
        "repo": build.name,
        "excerpts_saved": build.excerpts,
        "excerpts_left_out": build.left_out,
        "message": f"Saved {build.excerpts} sourced excerpts from '{build.name}' for article guideline '{article_guideline_id}'.",
    }
