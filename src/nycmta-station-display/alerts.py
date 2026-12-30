import requests
import gtfs_realtime_pb2
import os

# GTFS feed URL for alerts (combined feed for all services)
ALERTS_URL = "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/camsys%2Fsubway-alerts"

def fetch_mta_alerts():
    response = requests.get(ALERTS_URL)
    
    if response.status_code != 200:
        raise Exception(f"Failed to fetch alerts: {response.status_code} {response.reason}")
    
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.ParseFromString(response.content)

    alerts = []
    for entity in feed.entity:
        if entity.HasField('alert'):
            alert = entity.alert
            informed_entities = []
            for ie in alert.informed_entity:
                informed_entities.append({
                    "route_id": ie.route_id,
                    "trip_id": ie.trip.trip_id,
                    "stop_id": ie.stop_id
                })
            
            alerts.append({
                "header_text": alert.header_text.translation[0].text if alert.header_text.translation else "",
                "description_text": alert.description_text.translation[0].text if alert.description_text.translation else "",
                "effect": alert.effect,
                "informed_entities": informed_entities
            })
    
    return alerts

# Print alerts
if __name__ == "__main__":
    try:
        alerts = fetch_mta_alerts()
        for i, alert in enumerate(alerts, 1):
            print(f"\nAlert {i}")
            print("Header:", alert['header_text'])
            print("Description:", alert['description_text'])
            print("Effect:", alert['effect'])
            print("Informed Entities:", alert['informed_entities'])
    except Exception as e:
        print("Error:", e)