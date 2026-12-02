from django.urls import reverse

from ephios.core.models.events import AbstractParticipation, LocalParticipation, Shift
from ephios.plugins.questionnaires.models import Answer


def test_no_form_fields_on_plain_shift(django_app, plain_shift, volunteer):
    form = django_app.get(reverse("core:signup_action", args=[plain_shift.pk]), user=volunteer).form
    assert "questionnaires_save_answers" not in form.fields


def test_form_fields_with_questionnaire(django_app, shift_with_optional_text_question, volunteer):
    shift, question = shift_with_optional_text_question
    form = django_app.get(reverse("core:signup_action", args=[shift.pk]), user=volunteer).form

    assert "questionnaires_save_answers" in form.fields
    assert form["questionnaires_save_answers"]  # == True
    assert question.get_form_slug() in form.fields


def test_no_signup_form_if_only_optional_questions(
    django_app, shift_with_optional_text_question, volunteer
):
    shift, _ = shift_with_optional_text_question

    form = django_app.get(shift.event.get_absolute_url(), user=volunteer).form
    response = form.submit(name="signup_choice", value="sign_up").follow()
    shift.refresh_from_db()

    assert response.status_code == 200
    assert f"You have successfully requested a participation in {shift}." in response
    assert volunteer.as_participant() in shift.get_participants({
        AbstractParticipation.States.REQUESTED
    })


def test_signup_form_if_required_question(django_app, shift_with_required_text_question, volunteer):
    shift, question = shift_with_required_text_question

    form = django_app.get(shift.event.get_absolute_url(), user=volunteer).form
    response = form.submit(name="signup_choice", value="sign_up").follow()
    signup_form = response.form

    assert response.status_code == 200
    assert "We need some additional information to sign you up for this shift." in response
    assert "questionnaires_save_answers" in signup_form.fields
    assert question.get_form_slug() in signup_form.fields


def test_can_decline_with_required_question(
    django_app, shift_with_required_text_question, volunteer
):
    shift, _ = shift_with_required_text_question

    form = django_app.get(shift.event.get_absolute_url(), user=volunteer).form
    response = form.submit(name="signup_choice", value="decline").follow()
    shift.refresh_from_db()

    assert response.status_code == 200
    assert f"You have successfully declined {shift}." in response
    assert volunteer.as_participant() in shift.get_participants({
        AbstractParticipation.States.USER_DECLINED
    })


def test_autofill_saved_answers(
    django_app, shift_with_required_text_question, volunteer, saved_required_text_answer
):
    shift, question = shift_with_required_text_question

    form = django_app.get(shift.event.get_absolute_url(), user=volunteer).form
    response = form.submit(name="signup_choice", value="sign_up").follow()

    shift.refresh_from_db()
    answer = shift.participations.first().answer_set.first()

    assert response.status_code == 200
    assert f"You have successfully requested a participation in {shift}" in response
    assert volunteer.as_participant() in shift.get_participants({
        AbstractParticipation.States.REQUESTED
    })
    assert answer.question == question
    assert answer.answer == saved_required_text_answer.answer


def test_saved_answer_as_initial(
    django_app,
    shift_with_text_questions,
    volunteer,
    saved_optional_text_answer,
):
    shift, optional_question, required_question = shift_with_text_questions

    form = django_app.get(shift.event.get_absolute_url(), user=volunteer).form
    response = form.submit(name="signup_choice", value="sign_up").follow()
    signup_form = response.form

    assert response.status_code == 200
    assert "We need some additional information to sign you up for this shift." in response
    assert signup_form[optional_question.get_form_slug()].value == saved_optional_text_answer.answer
    assert required_question.get_form_slug() in signup_form.fields


def test_saved_answer_not_as_initial_when_usage_disabled(
    django_app,
    shift_with_text_questions,
    volunteer,
    saved_optional_text_answer,
):
    shift, optional_question, required_question = shift_with_text_questions
    optional_question.use_saved_answers = False
    optional_question.save()

    form = django_app.get(shift.event.get_absolute_url(), user=volunteer).form
    response = form.submit(name="signup_choice", value="sign_up").follow()
    signup_form = response.form

    assert signup_form[optional_question.get_form_slug()].value == ""


def test_show_choices(django_app, volunteer, shift_with_required_choice_question):
    shift, question = shift_with_required_choice_question

    form = django_app.get(shift.event.get_absolute_url(), user=volunteer).form
    response = form.submit(name="signup_choice", value="sign_up").follow()

    assert response.status_code == 200
    for choice in question.choices:
        assert response.html.find("input", attrs={"type": "radio", "value": choice["name"]})


def test_dont_show_exhausted_choices(
    django_app, volunteer, qualified_volunteer, shift_with_required_limited_choice_question
):
    shift, question = shift_with_required_limited_choice_question

    participation = LocalParticipation.objects.create(
        shift=shift, user=qualified_volunteer, state=AbstractParticipation.States.CONFIRMED
    )
    Answer.objects.create(participation=participation, question=question, answer="Choice #1")

    form = django_app.get(shift.event.get_absolute_url(), user=volunteer).form
    response = form.submit(name="signup_choice", value="sign_up").follow()

    assert response.status_code == 200
    assert not response.html.find("input", attrs={"type": "radio", "value": "Choice #1"})


def test_requested_participation_doesnt_exhaust_choice(
    django_app, volunteer, qualified_volunteer, shift_with_required_limited_choice_question
):
    shift, question = shift_with_required_limited_choice_question

    participation = LocalParticipation.objects.create(
        shift=shift, user=qualified_volunteer, state=AbstractParticipation.States.REQUESTED
    )
    Answer.objects.create(participation=participation, question=question, answer="Choice #1")

    form = django_app.get(shift.event.get_absolute_url(), user=volunteer).form
    response = form.submit(name="signup_choice", value="sign_up").follow()

    assert response.status_code == 200
    assert response.html.find("input", attrs={"type": "radio", "value": "Choice #1"})


def test_other_shift_doesnt_exhaust_choice(
    django_app, volunteer, qualified_volunteer, shift_with_required_limited_choice_question
):
    shift, question = shift_with_required_limited_choice_question

    other_shift = Shift.objects.get(pk=shift.pk)
    other_shift.pk = None
    other_shift.save()

    participation = LocalParticipation.objects.create(
        shift=other_shift, user=qualified_volunteer, state=AbstractParticipation.States.CONFIRMED
    )
    Answer.objects.create(participation=participation, question=question, answer="Choice #1")

    form = django_app.get(shift.event.get_absolute_url(), user=volunteer).forms[0]
    response = form.submit(name="signup_choice", value="sign_up").follow()

    assert response.status_code == 200
    assert response.html.find("input", attrs={"type": "radio", "value": "Choice #1"})
