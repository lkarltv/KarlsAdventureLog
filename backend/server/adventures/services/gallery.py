"""
A location's gallery (decision Q27): its own photos, then the photos of some of its visits, oldest
visit first, each marked with its visit (``gallery_visit``). The API's ``images``, the web story and
the story PDF all pick their photos here, so they show the same ones, with the same cover.
"""


def gallery_photos(location, visit_ids=None):
    """
    ``location``'s own photos, then the photos of its visits in ``visit_ids`` (all of them for None),
    oldest visit first, each with ``gallery_visit`` set, and ``gallery_cover`` on all. Reads the loaded ``images``, ``visits`` and
    ``visits__images``.
    """
    photos = list(location.images.all())
    visits = [visit for visit in location.visits.all() if visit_ids is None or visit.pk in visit_ids]
    visits.sort(key=lambda visit: (visit.start_date is None, visit.start_date or visit.created_at))
    for visit in visits:
        for photo in visit.images.all():
            photo.gallery_visit = visit
            photos.append(photo)
    cover = _cover(location, photos)
    for photo in photos:
        photo.gallery_cover = photo is cover
    return photos


def _cover(location, photos):
    """
    The visit photo chosen for the location, else its own primary one, else the primary one of its latest
    visit. None when nobody chose any: whoever shows the photos then starts with the first.
    """
    own = [photo for photo in photos if not hasattr(photo, 'gallery_visit')]
    chosen = [photo for photo in photos if photo.pk == location.cover_image_id]
    return next(
        (photo for photo in (*chosen, *own, *reversed(photos)) if photo in chosen or photo.is_primary), None,
    )


def choose_cover(location, photo):
    """Make ``photo``, one of ``location``'s own or of its visits, its cover."""
    from adventures.models import ContentImage, Location

    own = photo.content_object == location
    if own:
        ContentImage.objects.filter(
            content_type=photo.content_type, object_id=photo.object_id, is_primary=True,
        ).exclude(pk=photo.pk).update(is_primary=False)
        ContentImage.objects.filter(pk=photo.pk).update(is_primary=True)
    Location.objects.filter(pk=location.pk).update(cover_image=None if own else photo)


def story_visit_ids(collection):
    """
    The ids of the visits whose photos ``collection``'s published story shows: the trip's own, whoever
    went (``travelers.trip_visits_q``), not its places' visits from other trips. One query.
    """
    from adventures.services.travelers import trip_visits

    return set(trip_visits(collection).values_list('pk', flat=True))
