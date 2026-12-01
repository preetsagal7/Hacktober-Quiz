"""
Quiz engine — round info, start attempt, save answers, submit, violations, timer.
"""
import json
import random
from datetime import datetime, timezone, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func

from app.core.database import get_db
from app.core.deps import get_current_participant_with_consent
from app.models import (
    Participant, Round, Attempt, Answer, Question, AnswerOption,
    Violation, RoundStatus, AttemptStatus, ViolationType
)
from app.schemas.schemas import (
    RoundOut, StartAttemptResponse, SaveAnswerRequest, SaveAnswerResponse,
    SubmitAttemptResponse, AttemptStatusResponse, ViolationReport,
    ViolationResponse, QuestionOut, AnswerOptionOut
)

router = APIRouter(prefix="/quiz", tags=["Quiz"])


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _shuffle_questions(questions: list, seed: str) -> list:
    rng = random.Random(seed)
    questions_copy = list(questions)
    rng.shuffle(questions_copy)
    return questions_copy


def _shuffle_options(options: list, seed: str) -> list:
    rng = random.Random(seed)
    options_copy = list(options)
    rng.shuffle(options_copy)
    return options_copy


@router.get("/rounds", response_model=List[RoundOut])
async def get_rounds(
    participant: Participant = Depends(get_current_participant_with_consent),
    db: AsyncSession = Depends(get_db),
):
    """Get all rounds and their current status with participant's own attempt state."""
    from app.models import Event
    event_result = await db.execute(select(Event).where(Event.is_active == True))
    event = event_result.scalar_one_or_none()
    if not event:
        return []

    result = await db.execute(
        select(Round).where(Round.event_id == event.id).order_by(Round.round_number)
    )
    rounds = result.scalars().all()

    # Get participant's attempts
    attempts_res = await db.execute(
        select(Attempt).where(Attempt.participant_id == participant.id)
    )
    attempts_map = {a.round_id: a for a in attempts_res.scalars().all()}

    output = []
    for r in rounds:
        ro = RoundOut.model_validate(r)
        att = attempts_map.get(r.id)
        if att:
            ro.my_attempt_status = att.status.value
            # Do not show score to participants unless admin has published round results
            ro.my_score = att.score if r.results_published_at is not None else None
        output.append(ro)

    return output


@router.get("/rounds/{round_id}", response_model=RoundOut)
async def get_round(
    round_id: str,
    participant: Participant = Depends(get_current_participant_with_consent),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Round).where(Round.id == round_id))
    round_ = result.scalar_one_or_none()
    if not round_:
        raise HTTPException(status_code=404, detail="Round not found.")

    ro = RoundOut.model_validate(round_)
    att_res = await db.execute(
        select(Attempt).where(and_(Attempt.participant_id == participant.id, Attempt.round_id == round_id))
    )
    att = att_res.scalar_one_or_none()
    if att:
        ro.my_attempt_status = att.status.value
        # Do not show score to participants unless admin has published round results
        ro.my_score = att.score if round_.results_published_at is not None else None
    return ro


@router.post("/rounds/{round_id}/start", response_model=StartAttemptResponse)
async def start_attempt(
    round_id: str,
    participant: Participant = Depends(get_current_participant_with_consent),
    db: AsyncSession = Depends(get_db),
):
    """Start or resume a quiz attempt."""
    result = await db.execute(select(Round).where(Round.id == round_id))
    round_ = result.scalar_one_or_none()
    if not round_:
        raise HTTPException(status_code=404, detail="Round not found.")

    if round_.status != RoundStatus.OPEN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Round is not open. Current status: {round_.status.value}",
        )

    # Check existing attempt
    existing_result = await db.execute(
        select(Attempt).where(
            and_(
                Attempt.participant_id == participant.id,
                Attempt.round_id == round_id,
            )
        )
    )
    existing = existing_result.scalar_one_or_none()

    now = datetime.now(timezone.utc)

    if existing:
        if existing.status == AttemptStatus.IN_PROGRESS:
            # Resume existing attempt — check deadline
            if existing.deadline_at and _ensure_utc(existing.deadline_at) < now:
                # Timed out — finalize
                existing.status = AttemptStatus.TIMED_OUT
                await _finalize_attempt(existing, round_, db)
                await db.commit()
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Your attempt has timed out and has been finalized.",
                )
            # Return existing attempt data
            questions = await _get_attempt_questions(existing, round_, db)
            return StartAttemptResponse(
                attempt_id=existing.id,
                round_id=round_id,
                deadline_at=existing.deadline_at,
                questions=questions,
                server_time=now,
            )
        elif existing.status in (AttemptStatus.SUBMITTED, AttemptStatus.TERMINATED, AttemptStatus.TIMED_OUT):
            # If access was restored or exception granted by admin, allow student to take test again
            if existing.is_exception_restart and participant.is_eligible:
                existing.status = AttemptStatus.IN_PROGRESS
                existing.score = None
                existing.correct_count = 0
                existing.incorrect_count = 0
                existing.unanswered_count = 0
                existing.submitted_at = None
                existing.finalized_at = None
                existing.termination_reason = None
                existing.started_at = now
                existing.deadline_at = now + timedelta(minutes=round_.duration_minutes)
                await db.execute(
                    update(Answer)
                    .where(Answer.attempt_id == existing.id)
                    .values(
                        selected_option_id=None,
                        is_correct=None,
                        points_awarded=None,
                        client_saved_at=None,
                    )
                )
                await db.commit()
                questions = await _get_attempt_questions(existing, round_, db)
                return StartAttemptResponse(
                    attempt_id=existing.id,
                    round_id=round_id,
                    deadline_at=existing.deadline_at,
                    questions=questions,
                    server_time=now,
                )

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"You have already completed this test for USN {participant.usn} (Status: {existing.status.value}). Only one test attempt is permitted per USN.",
            )

    # Create new attempt
    deadline = now + timedelta(minutes=round_.duration_minutes)

    # Get active questions for round
    q_result = await db.execute(
        select(Question).where(
            and_(Question.round_id == round_id, Question.is_active == True)
        )
    )
    all_questions = q_result.scalars().all()

    if len(all_questions) < round_.question_count:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Not enough active questions. Need {round_.question_count}, found {len(all_questions)}.",
        )

    # Shuffle and select questions
    seed = f"{participant.id}-{round_id}"
    if round_.randomize_questions:
        selected = _shuffle_questions(all_questions, seed)[: round_.question_count]
    else:
        selected = all_questions[: round_.question_count]

    q_order = [q.id for q in selected]
    opt_order_map = {}

    if round_.randomize_options:
        for q in selected:
            opt_result = await db.execute(
                select(AnswerOption).where(AnswerOption.question_id == q.id)
            )
            opts = opt_result.scalars().all()
            shuffled_opts = _shuffle_options(opts, f"{seed}-{q.id}")
            opt_order_map[q.id] = [o.id for o in shuffled_opts]

    attempt = Attempt(
        participant_id=participant.id,
        round_id=round_id,
        status=AttemptStatus.IN_PROGRESS,
        deadline_at=deadline,
        question_order=json.dumps(q_order),
        option_order_map=json.dumps(opt_order_map),
    )
    db.add(attempt)
    await db.flush()

    # Pre-create answer rows (unanswered)
    for q in selected:
        answer = Answer(
            attempt_id=attempt.id,
            question_id=q.id,
            selected_option_id=None,
        )
        db.add(answer)

    await db.commit()
    await db.refresh(attempt)

    questions = await _get_attempt_questions(attempt, round_, db)

    return StartAttemptResponse(
        attempt_id=attempt.id,
        round_id=round_id,
        deadline_at=deadline,
        questions=questions,
        server_time=now,
    )


async def _get_attempt_questions(
    attempt: Attempt, round_: Round, db: AsyncSession
) -> List[QuestionOut]:
    """Return questions in attempt order without correct answers."""
    q_order = json.loads(attempt.question_order or "[]")
    opt_order_map = json.loads(attempt.option_order_map or "{}")

    # Fetch all questions in one query
    q_result = await db.execute(
        select(Question).where(Question.id.in_(q_order))
    )
    questions_map = {q.id: q for q in q_result.scalars().all()}

    output = []
    for idx, q_id in enumerate(q_order):
        q = questions_map.get(q_id)
        if not q:
            continue

        # Fetch options
        opt_result = await db.execute(
            select(AnswerOption).where(AnswerOption.question_id == q_id)
        )
        all_opts = {o.id: o for o in opt_result.scalars().all()}

        # Apply option order
        if q_id in opt_order_map:
            opts_ordered = [all_opts[oid] for oid in opt_order_map[q_id] if oid in all_opts]
        else:
            opts_ordered = sorted(all_opts.values(), key=lambda o: o.display_order)

        # Build without correct answer, assigning sequential labels A, B, C, D in order
        LABELS = ["A", "B", "C", "D", "E", "F", "G", "H"]
        options_out = [
            AnswerOptionOut(
                id=o.id,
                option_label=LABELS[i] if i < len(LABELS) else chr(65 + i),
                option_text=o.option_text,
                display_order=i,
            )
            for i, o in enumerate(opts_ordered)
        ]

        correct_count = sum(1 for o in opts_ordered if o.is_correct)

        output.append(
            QuestionOut(
                id=q.id,
                question_text=q.question_text,
                topic=q.topic,
                difficulty=q.difficulty,
                point_value=q.point_value,
                code_snippet=q.code_snippet,
                image_url=q.image_url,
                options=options_out,
                allow_multiple=correct_count > 1,
                display_order=idx,
            )
        )

    return output


@router.post("/attempts/{attempt_id}/save", response_model=SaveAnswerResponse)
async def save_answer(
    attempt_id: str,
    body: SaveAnswerRequest,
    participant: Participant = Depends(get_current_participant_with_consent),
    db: AsyncSession = Depends(get_db),
):
    """Autosave an answer — idempotent."""
    now = datetime.now(timezone.utc)

    attempt = await _get_active_attempt(attempt_id, participant.id, db)

    # Check deadline
    if attempt.deadline_at and _ensure_utc(attempt.deadline_at) < now:
        attempt.status = AttemptStatus.TIMED_OUT
        round_result = await db.execute(select(Round).where(Round.id == attempt.round_id))
        round_ = round_result.scalar_one_or_none()
        if round_:
            await _finalize_attempt(attempt, round_, db)
        await db.commit()
        raise HTTPException(status_code=403, detail="Attempt has timed out.")

    # Validate question belongs to this attempt
    q_order = json.loads(attempt.question_order or "[]")
    if body.question_id not in q_order:
        raise HTTPException(status_code=400, detail="Question not part of this attempt.")

    # Determine selected option IDs (supports single or multi-select)
    if body.selected_option_ids is not None:
        chosen_ids = list(dict.fromkeys(oid for oid in body.selected_option_ids if oid))
    elif body.selected_option_id:
        chosen_ids = [body.selected_option_id]
    else:
        chosen_ids = []

    # Validate all chosen options belong to question
    if chosen_ids:
        opt_result = await db.execute(
            select(AnswerOption.id).where(
                and_(
                    AnswerOption.id.in_(chosen_ids),
                    AnswerOption.question_id == body.question_id,
                )
            )
        )
        valid_ids = {row[0] for row in opt_result.all()}
        if len(valid_ids) != len(chosen_ids):
            raise HTTPException(status_code=400, detail="One or more options do not belong to this question.")

    single_id = chosen_ids[0] if len(chosen_ids) == 1 else None
    ids_json = json.dumps(chosen_ids) if chosen_ids else None

    # Upsert answer
    ans_result = await db.execute(
        select(Answer).where(
            and_(Answer.attempt_id == attempt_id, Answer.question_id == body.question_id)
        )
    )
    answer = ans_result.scalar_one_or_none()

    if answer:
        answer.selected_option_id = single_id
        answer.selected_option_ids = ids_json
        answer.saved_at = now
        answer.client_saved_at = body.client_timestamp
    else:
        answer = Answer(
            attempt_id=attempt_id,
            question_id=body.question_id,
            selected_option_id=single_id,
            selected_option_ids=ids_json,
            saved_at=now,
            client_saved_at=body.client_timestamp,
        )
        db.add(answer)

    await db.commit()
    return SaveAnswerResponse(saved=True, question_id=body.question_id, server_timestamp=now)


@router.post("/attempts/{attempt_id}/submit", response_model=SubmitAttemptResponse)
async def submit_attempt(
    attempt_id: str,
    participant: Participant = Depends(get_current_participant_with_consent),
    db: AsyncSession = Depends(get_db),
):
    """Final submission — score and finalize."""
    attempt = await _get_active_attempt(attempt_id, participant.id, db)

    round_result = await db.execute(select(Round).where(Round.id == attempt.round_id))
    round_ = round_result.scalar_one_or_none()

    now = datetime.now(timezone.utc)
    attempt.status = AttemptStatus.SUBMITTED
    attempt.submitted_at = now

    await _finalize_attempt(attempt, round_, db)
    await db.commit()
    await db.refresh(attempt)

    return SubmitAttemptResponse(
        attempt_id=attempt.id,
        status=attempt.status.value,
        score=None,
        correct_count=None,
        incorrect_count=None,
        unanswered_count=None,
        submitted_at=attempt.submitted_at,
        message="Your submission has been recorded successfully. Results will be announced after evaluation.",
    )


@router.get("/attempts/{attempt_id}/status", response_model=AttemptStatusResponse)
async def get_attempt_status(
    attempt_id: str,
    participant: Participant = Depends(get_current_participant_with_consent),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Attempt).where(
            and_(Attempt.id == attempt_id, Attempt.participant_id == participant.id)
        )
    )
    attempt = result.scalar_one_or_none()
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found.")

    now = datetime.now(timezone.utc)
    seconds_remaining = None
    if attempt.deadline_at and attempt.status == AttemptStatus.IN_PROGRESS:
        seconds_remaining = max(0, (_ensure_utc(attempt.deadline_at) - now).total_seconds())

    ans_count_result = await db.execute(
        select(func.count(Answer.id)).where(
            and_(Answer.attempt_id == attempt_id, Answer.selected_option_id.is_not(None))
        )
    )
    answers_saved = ans_count_result.scalar() or 0

    return AttemptStatusResponse(
        attempt_id=attempt.id,
        status=attempt.status.value,
        deadline_at=attempt.deadline_at,
        server_time=now,
        seconds_remaining=seconds_remaining,
        answers_saved=answers_saved,
    )


@router.get("/attempts/{attempt_id}/answers")
async def get_attempt_answers(
    attempt_id: str,
    participant: Participant = Depends(get_current_participant_with_consent),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Attempt).where(
            and_(Attempt.id == attempt_id, Attempt.participant_id == participant.id)
        )
    )
    attempt = result.scalar_one_or_none()
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found.")

    ans_result = await db.execute(
        select(Answer).where(Answer.attempt_id == attempt_id)
    )
    answers = ans_result.scalars().all()
    single_map = {}
    multi_map = {}
    for a in answers:
        if a.selected_option_ids:
            try:
                ids = json.loads(a.selected_option_ids)
                if ids:
                    multi_map[a.question_id] = ids
                    single_map[a.question_id] = ids[0]
            except Exception:
                pass
        elif a.selected_option_id is not None:
            single_map[a.question_id] = a.selected_option_id
            multi_map[a.question_id] = [a.selected_option_id]
    return {
        "attempt_id": attempt_id,
        "answers": single_map,
        "multi_answers": multi_map,
    }


@router.post("/attempts/{attempt_id}/violation", response_model=ViolationResponse)
async def report_violation(
    attempt_id: str,
    body: ViolationReport,
    request: Request,
    participant: Participant = Depends(get_current_participant_with_consent),
    db: AsyncSession = Depends(get_db),
):
    """Record a proctoring violation event."""
    result = await db.execute(
        select(Attempt).where(
            and_(Attempt.id == attempt_id, Attempt.participant_id == participant.id)
        )
    )
    attempt = result.scalar_one_or_none()
    if not attempt or attempt.status != AttemptStatus.IN_PROGRESS:
        return ViolationResponse(
            recorded=False,
            resulted_in_termination=False,
            message="Attempt not active.",
        )

    # Map violation type
    try:
        vtype = ViolationType(body.violation_type)
    except ValueError:
        vtype = ViolationType.WINDOW_BLUR

    round_result = await db.execute(select(Round).where(Round.id == attempt.round_id))
    round_ = round_result.scalar_one_or_none()

    terminate = False
    if round_ and round_.violation_policy.value == "strict":
        terminate = True

    violation = Violation(
        attempt_id=attempt_id,
        participant_id=participant.id,
        violation_type=vtype,
        detected_at_client=body.detected_at,
        policy_applied=round_.violation_policy if round_ else None,
        resulted_in_termination=terminate,
    )
    db.add(violation)

    if terminate:
        attempt.status = AttemptStatus.TERMINATED
        attempt.termination_reason = f"Proctoring violation: {vtype.value}"
        if round_:
            await _finalize_attempt(attempt, round_, db)

    await db.commit()

    return ViolationResponse(
        recorded=True,
        resulted_in_termination=terminate,
        message=(
            "Your attempt has been terminated due to a proctoring violation."
            if terminate
            else "Violation recorded. This is a warning."
        ),
    )


async def _get_active_attempt(attempt_id: str, participant_id: str, db: AsyncSession) -> Attempt:
    result = await db.execute(
        select(Attempt).where(
            and_(
                Attempt.id == attempt_id,
                Attempt.participant_id == participant_id,
                Attempt.status == AttemptStatus.IN_PROGRESS,
            )
        )
    )
    attempt = result.scalar_one_or_none()
    if not attempt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active attempt not found. It may have already been finalized.",
        )
    return attempt


async def _finalize_attempt(attempt: Attempt, round_: Round, db: AsyncSession):
    """Score the attempt server-side."""
    now = datetime.now(timezone.utc)

    # Fetch all answers for this attempt
    ans_result = await db.execute(
        select(Answer).where(Answer.attempt_id == attempt.id)
    )
    answers = ans_result.scalars().all()

    # Fetch all correct options for every question in these answers
    q_ids = list({a.question_id for a in answers})
    correct_by_q: dict[str, set[str]] = {}
    if q_ids:
        opt_result = await db.execute(
            select(AnswerOption.question_id, AnswerOption.id).where(
                and_(AnswerOption.question_id.in_(q_ids), AnswerOption.is_correct == True)
            )
        )
        for q_id, opt_id in opt_result.all():
            correct_by_q.setdefault(q_id, set()).add(opt_id)

    total_score = 0.0
    correct = 0
    incorrect = 0
    unanswered = 0

    for answer in answers:
        selected_set: set[str] = set()
        if answer.selected_option_ids:
            try:
                selected_set = set(json.loads(answer.selected_option_ids))
            except Exception:
                selected_set = set()
        elif answer.selected_option_id:
            selected_set = {answer.selected_option_id}

        correct_set = correct_by_q.get(answer.question_id, set())

        if not selected_set:
            answer.is_correct = None
            answer.points_awarded = round_.points_unanswered
            total_score += round_.points_unanswered
            unanswered += 1
        elif selected_set == correct_set and len(correct_set) > 0:
            answer.is_correct = True
            answer.points_awarded = round_.points_correct
            total_score += round_.points_correct
            correct += 1
        else:
            answer.is_correct = False
            answer.points_awarded = round_.points_incorrect
            total_score += round_.points_incorrect
            incorrect += 1

    attempt.score = total_score
    attempt.correct_count = correct
    attempt.incorrect_count = incorrect
    attempt.unanswered_count = unanswered
    attempt.finalized_at = now
