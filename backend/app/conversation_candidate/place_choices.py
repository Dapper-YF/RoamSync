"""Verified provider alternatives requiring an explicit user identity choice."""
from app.planning_continuation import PreviewNeedsInput


class PlaceChoiceRequired(PreviewNeedsInput):
    def __init__(self, query, choices, request):
        self.query = query
        self.choices = choices
        self.request = request
        options = '；'.join(f'{place.name}（{place.address or place.district or place.city}）' for place in choices[:5])
        super().__init__(f'请确认「{query}」对应的地点：{options}。选择后我会继续调整行程。')
