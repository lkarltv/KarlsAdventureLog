"""Work done after the request that caused it."""

from procrastinate.contrib.django import app


@app.task(name='mountains.match_activity', queue='default')
def match_activity(activity_id):
    """Log the user's peaks a new recording went over."""
    from adventures.models import Activity
    from mountains.services import peaks

    activity = Activity.objects.filter(pk=activity_id).select_related('visit').first()
    if activity is not None:
        peaks.match_activity(activity)


@app.task(name='mountains.match_peak', queue='default')
def match_peak(peak_id):
    """Log a new peak for the recordings that already went over it."""
    from mountains.models import Peak
    from mountains.services import peaks

    peak = Peak.objects.filter(pk=peak_id).select_related('user').first()
    if peak is not None:
        peaks.match_peak(peak)
