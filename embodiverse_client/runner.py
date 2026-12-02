"""Run a local policy against operator-scheduled episodes or unified Socket/Harbor sessions."""

import time


def run(evaluations, submission_id, policy, *, poll_seconds=2, wait_seconds=3600):
    deadline = time.monotonic() + wait_seconds
    completed = set()
    while time.monotonic() < deadline:
        state = evaluations.status(submission_id)
        if state["status"] in {"completed", "published", "interrupted", "rejected"}:
            return state
        active = state.get("active_episode")
        if not active or active["id"] in completed:
            time.sleep(poll_seconds)
            continue
        env = evaluations.episode(state)
        if env.start()["finished"]:
            completed.add(active["id"])
            continue
        bind = getattr(policy, "bind_environment", None)
        if callable(bind):
            bind(env)
        policy.reset(env.describe())
        while not env.status()["finished"]:
            observation = env.observe()
            if observation.get("terminated") or env.status()["finished"]:
                break
            command = policy.act(observation)
            if not isinstance(command, dict) or "action" not in command:
                raise ValueError("policy.act must return an action argument object")
            reply = env.act(**command)
            if reply.get("terminated"):
                break
        completed.add(active["id"])
    raise TimeoutError(
        "Stopped waiting; this does not cancel or reset an official episode"
    )


def run_session(
    session,
    policy,
    *,
    warmup_timeout: float = 1800.0,
    max_iterations: int = 1000,
    on_progress=None,
) -> dict:
    """Execute a local policy over a UnifiedEpisodeSession (remote WebSocket or local Harbor Unix socket).

    1. Waits for `QUEUED -> WARMING_UP -> READY` before starting interaction.
    2. Starts the automatic 3s background heartbeat guard (renewing the 10s server idle lease).
    3. Steps `policy.act(observation)` using sparse `get_obs()` rendering while server records `trajectory.npz`.
    4. Returns the final verified session result.
    """
    with session as env:
        description, observation = env.wait_until_ready(
            timeout=warmup_timeout, on_progress=on_progress
        )
        bind = getattr(policy, "bind_environment", None)
        if callable(bind):
            bind(env)
        policy.reset(description)
        iterations = 0
        while not env.finished and not observation.get("terminated", False):
            if iterations >= max_iterations:
                break
            command = policy.act(observation)
            if not isinstance(command, dict) or "action" not in command:
                raise ValueError("policy.act must return an action argument object")
            steps = int(command.get("steps", 1))
            reasoning = command.get("reasoning")
            render_obs = bool(command.get("render_obs", True))
            reply = env.act(
                command["action"],
                steps=steps,
                reasoning=reasoning,
                render_obs=render_obs,
            )
            if reply.get("terminated") or env.finished:
                break
            observation = reply if render_obs else env.get_obs(include_media=True)
            iterations += 1
        return env.result()
