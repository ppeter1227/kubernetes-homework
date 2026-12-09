Fault Tolerance & Kubernetes Concepts Explanation (Task 7.3)

1. Role of a Deployment:
   Manages stateless application Pods and ReplicaSets declaratively, ensuring the desired number of replicas are running and performing controlled rolling updates and rollbacks.

2. Role of a ReplicaSet:
   Maintains a stable set of identical Pod replicas running at any given time, automatically creating replacement Pods if any Pod fails or is manually deleted.

3. Role of a Service:
   Exposes a set of Pods as a stable network endpoint (ClusterIP or NodePort) with a fixed DNS name, load-balancing incoming requests across all healthy Pods matching its selector.

4. Why deleting a Pod does not permanently break the application:
   Pods are designed to be ephemeral. When a Pod is deleted, the ReplicaSet controller immediately detects that the actual replica count is below the desired count and schedules a new Pod, while the Service routes traffic only to ready Pods.

5. What happens to the HPA replica count when a Python Pod is deleted:
   The HPA's desired replica target does not drop when a single Pod is deleted; the ReplicaSet immediately creates a replacement Pod to maintain the target count, and HPA only adjusts the replica count later if average CPU utilization across the active Pods changes.
