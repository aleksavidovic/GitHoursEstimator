#!/usr/bin/env python3

import os
import subprocess
from collections import defaultdict
from tqdm import tqdm
from datetime import date, timedelta, datetime

def find_git_repositories(path):
    """Recursively finds all .git directories within a given path."""
    repositories = []
    for root, dirs, files in os.walk(path):
        if ".git" in dirs:
            repositories.append(root)
            # Don't traverse further into this directory
            dirs[:] = []
    return repositories

def calculate_hours_from_git_log(repo_path, author_email, since_date, until_date, max_hours_between, default_minutes):
    """
    Calculates commit hours for a single author by analyzing git log output directly.
    This avoids relying on the buggy 'git-hours' external tool.
    """
    total_hours = 0.0
    try:
        # Construct the git log command.
        # --reverse gets commits in chronological order.
        # %at gives the author timestamp as a Unix epoch.
        log_command = [
            "git", "log", "--pretty=format:%at", "--reverse",
            f"--since={since_date}", f"--until={until_date}",
            f"--author={author_email}"
        ]
        
        result = subprocess.run(
            log_command,
            cwd=repo_path,
            capture_output=True,
            text=True,
            check=True
        )

        output = result.stdout.strip()
        if not output:
            return 0.0

        timestamps = [int(ts) for ts in output.splitlines()]
        
        if not timestamps:
            return 0.0

        total_seconds = 0
        # Credit the first commit of the session with the default time
        total_seconds += default_minutes * 60

        # Iterate through the rest of the commits to calculate time deltas
        for i in range(1, len(timestamps)):
            delta_seconds = timestamps[i] - timestamps[i-1]
            
            # If the gap between commits is too long, credit a default amount of time
            if delta_seconds > max_hours_between * 3600:
                total_seconds += default_minutes * 60
            # Otherwise, credit the actual time between commits
            else:
                total_seconds += delta_seconds
        
        total_hours = total_seconds / 3600.0

    except (subprocess.CalledProcessError, FileNotFoundError):
        # This can happen for empty repos or if git is not found.
        return 0.0
    
    return total_hours

def main():
    """Main function to find repos, calculate git hours, and aggregate results."""
    
    # --- CONFIGURATION ---
    ALLOWED_EMAILS = ["aleksavidovic8@gmail.com"]
    projects_dir = os.path.expanduser("~/Projects")
    MONTHS_TO_ANALYZE = 3
    # This logic mimics 'git-hours': if the time between two commits is more than
    # this many hours, it's considered a new session.
    MAX_HOURS_BETWEEN_COMMITS = 4
    # For a new session (or the first commit), credit this many minutes.
    DEFAULT_MINUTES_PER_COMMIT = 30
    # -------------------

    if not os.path.isdir(projects_dir):
        print(f"Error: Directory not found at {projects_dir}")
        return

    print(f"Searching for Git repositories in {projects_dir}...")
    repositories = find_git_repositories(projects_dir)
    print(f"Found {len(repositories)} repositories. Aggregating hours for: {', '.join(ALLOWED_EMAILS)}\n")

    today = date.today()
    date_ranges = []
    current_start_date = today.replace(day=1)

    for _ in range(MONTHS_TO_ANALYZE):
        next_month_val = (current_start_date.month % 12) + 1
        next_year_val = current_start_date.year + (1 if current_start_date.month == 12 else 0)
        end_of_month = date(next_year_val, next_month_val, 1) - timedelta(days=1)

        month_key = current_start_date.strftime("%Y-%m")
        date_ranges.append((month_key, current_start_date.isoformat(), end_of_month.isoformat()))
        
        current_start_date = (current_start_date - timedelta(days=1)).replace(day=1)
    
    date_ranges.reverse()

    monthly_totals = defaultdict(lambda: defaultdict(float))
    monthly_project_totals = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    
    for repo in tqdm(repositories, desc="Processing repos", unit="repo", ncols=100):
        project_name = os.path.basename(repo)
        for month_key, start_str, end_str in date_ranges:
            for email in ALLOWED_EMAILS:
                hours = calculate_hours_from_git_log(
                    repo, email, start_str, end_str,
                    MAX_HOURS_BETWEEN_COMMITS, DEFAULT_MINUTES_PER_COMMIT
                )
                if hours > 0:
                    monthly_totals[month_key][email] += hours
                    monthly_project_totals[month_key][project_name][email] += hours
    
    print("\n--- Monthly Git Hours Summary ---")
    
    author_grand_totals = defaultdict(float)
    has_data = False
    
    all_months = sorted(list(monthly_totals.keys()))

    for month in all_months:
        print(f"\nMonth: {month}")
        month_data = monthly_totals[month]
        if not month_data:
            print("  No activity found.")
            continue
        
        has_data = True
        for email, hours in sorted(month_data.items()):
            author_grand_totals[email] += hours
            print(f"  - {email}: {hours:.2f} hours")

        # Get and print top projects for this month
        projects_this_month = monthly_project_totals[month]
        
        project_total_hours = defaultdict(float)
        for project, author_data in projects_this_month.items():
            for hours in author_data.values():
                project_total_hours[project] += hours
        
        if project_total_hours:
            sorted_projects = sorted(project_total_hours.items(), key=lambda item: item[1], reverse=True)
            
            print("\n    Top 3 Projects:")
            for project_name, total_hours in sorted_projects[:3]:
                print(f"      - {project_name}: {total_hours:.2f} hours")

    if not has_data:
        print(f"No git hours data found for the specified authors in the last {MONTHS_TO_ANALYZE} months.")
        return
            
    print(f"\n--- Total Summary (Last {MONTHS_TO_ANALYZE} Months) ---")
    for email, total_hours in sorted(author_grand_totals.items()):
        print(f"  - {email}: {total_hours:.2f} hours")

if __name__ == "__main__":
    main()


