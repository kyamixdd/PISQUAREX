import time


def retry_operation(operation, max_attempts=3, backoff_factor=1):
    attempts = 0
    while attempts < max_attempts:
        try:
            return operation()  # Attempt to execute the operation
        except Exception:
            attempts += 1
            if attempts == max_attempts:
                raise  # Re-raise the last exception if max attempts reached
            time.sleep(backoff_factor * (2 ** (attempts - 1)))  # Exponential backoff
