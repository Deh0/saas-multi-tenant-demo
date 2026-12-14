from django.urls import path

from .views import ModerateView, ModerationView, MyReviewsView, ReviewsView

urlpatterns = [
    path("", ReviewsView.as_view(), name="reviews"),
    path("mine/", MyReviewsView.as_view(), name="reviews-mine"),
    path("moderation/", ModerationView.as_view(), name="reviews-moderation"),
    path("<int:review_id>/moderate/", ModerateView.as_view(), name="reviews-moderate"),
]
