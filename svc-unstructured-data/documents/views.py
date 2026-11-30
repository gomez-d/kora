import secrets
from django.conf import settings
from datetime import datetime, timezone
from rest_framework import status, serializers
from rest_framework.response import Response
from rest_framework.views import APIView
from documents.database import (
    ai_recommendations_collection,
    logs_collection,
    ml_results_collection
)
from documents.serializers import (
    FlexibleDocumentSerializer,
    FlexibleDocumentUpdateSerializer,
    IdentityEventSerializer
)
from pymongo import ReturnDocument
from pymongo.errors import PyMongoError
from bson import ObjectId
from bson.errors import InvalidId

# Map each supported document type to its MongoDB collection.
COLLECTIONS = {
    'ai_recommendations': ai_recommendations_collection,
    'ml_results': ml_results_collection,
    'logs': logs_collection
}

def is_authenticated_internal_service(request):
    """
    Validate the shared token used for internal service requests.
    """

    expected_token = settings.UNSTRUCTURED_DATA_SERVICE_TOKEN

    if not expected_token:
        return False

    auth_header = request.headers.get('Authorization', '')
    expected_header = f'Bearer {expected_token}'

    return secrets.compare_digest(auth_header, expected_header)

def serialize_document(document):
    """
    Convert MongoDB-specific values into JSON-compatible values.

    MongoDB objectId values are converted to strings before returning
    the document through the API.
    """
    document['_id'] = str(document['_id'])

    return document

class DocumentCreateView(APIView):
    """
    API endpoint used to create flexible documents in MongoDB.

    The document_type field determines the target collection and the
    document field contains the flexible data to be stored.
    """

    def post(self, request):

        # Authenticate internal services before validating AI result content.
        requested_document_type = (
            request.data.get('document_type')
            if isinstance(request.data, dict)
            else None
        )

        if requested_document_type in ('ai_recommendations', 'ml_results'):
            if not is_authenticated_internal_service(request):
                return Response(
                    {
                        'success': False,
                        'message': 'Internal service authentication is required.'
                    },
                    status=status.HTTP_401_UNAUTHORIZED
                )

        # Validate the basic request structure.
        serializer = FlexibleDocumentSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                {
                    'success': False,
                    'message': 'Validation error.',
                    'errors': serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        document_type = serializer.validated_data['document_type']
        document = serializer.validated_data['document']

        # Require all new AI documents to follow the processing lifecycle.
        if document_type in ('ai_recommendations', 'ml_results'):
            if 'request_id' not in document:
                return Response(
                    {
                        "success": False,
                        "message": 'A request identifier is required.'
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            if document.get('status') != 'pending':
                return Response(
                    {
                        'success': False,
                        'message': (
                            'New AI processing requests must start '
                            'with pending status.'
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

        # Verify that the document belongs to the forwarded user.
        if document_type in ('ai_recommendations', 'ml_results'):
            header_user_id = request.headers.get('X-User-ID')

            if not header_user_id:
                return Response(
                    {
                        'success': False,
                        'message': 'Authenticated user identifier is required.'
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            uuid_field = serializers.UUIDField()

            try:
                authenticated_user_id = uuid_field.run_validation(
                    header_user_id
                )
            except serializers.ValidationError:
                return Response(
                    {
                        'success': False,
                        'message': 'Invalid authenticated user identifier.'
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            if document['user_id'] != authenticated_user_id:
                return Response(
                    {
                        'success': False,
                        'message': 'Document ownership does not match the authenticated user.'
                    },
                    status=status.HTTP_403_FORBIDDEN
                )

        # Add the default date field depending on the document type.
        if document_type in ['ai_recommendations', 'ml_results']:
            document.setdefault(
                'created_at',
                datetime.now(timezone.utc)
            )

        if document_type == 'logs':
            document.setdefault(
                'timestamp',
                datetime.now(timezone.utc)
            )

        # Select the MongoDB collection associated with the document type.
        collection = COLLECTIONS[document_type]

        # Store the flexible document and handle MongoDB persistence errors.
        try:
            result = collection.insert_one(document)
        except PyMongoError:
            return Response(
                {
                    'success': False,
                    'message': 'Database persistence error.'
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                'success': True,
                'message': 'Document created successfully.',
                'data': {
                    'id': str(result.inserted_id),
                    'document_type': document_type
                },
            },
            status=status.HTTP_201_CREATED,
        )

class DocumentListView(APIView):
    """
    API endpoint used to retrieve documents from a MongoDB collection.
    """

    def get(self, request, document_type):
        # Prevent unrestricted listing of user-associated AI results.
        if document_type in ('ai_recommendations', 'ml_results'):
            return Response(
                {
                    'success': False,
                    'message': 'Direct access to AI results is not allowed.'
                },
                status=status.HTTP_403_FORBIDDEN
            )


        # Validate that the requested document type is supported.
        if document_type not in COLLECTIONS:
            return Response(
                {
                    'success': False,
                    'message': 'Invalid document type.'
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        collection = COLLECTIONS[document_type]

        # Retrieve all documents and handle MongoDB persistence errors.
        try:
            documents = [
                serialize_document(document)
                for document in collection.find()
            ]
        except PyMongoError:
            return Response(
                {
                    'success': False,
                    'message': 'Database persistence error.',
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                'success': True,
                'message': 'Documents retrieved successfully.',
                'data': documents,
            },
            status=status.HTTP_200_OK
        )

class DocumentDetailView(APIView):
    """
    API endpoint used to retrieve a specific MongoDB document by its ID.
    """
    def get(self, request, document_type, document_id):
        # Prevent direct retrieval of user-associated AI results.
        if document_type in ('ai_recommendations', 'ml_results'):
            return Response(
                {
                    'success': False,
                    'message': 'Direct access to AI results is not allowed.'
                },
                status=status.HTTP_403_FORBIDDEN
            )

        # Validate that the requested document type is supported.
        if document_type not in COLLECTIONS:
            return Response(
                {
                    'success': False,
                    'message': 'Invalid document type.'
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            object_id = ObjectId(document_id)
        except InvalidId:
            return Response(
                {
                    'success': False,
                    'message': 'Invalid document ID.',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        collection = COLLECTIONS[document_type]

        # Retrieve the document and handle MongoDB persistence errors.
        try:
            document = collection.find_one({'_id': object_id})
        except PyMongoError:
            return Response(
                {
                    'success': False,
                    'message': 'Database persistence error.',
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        if document is None:
            return Response(
                {
                    'success': False,
                    'message': 'Document not found.',
                },
                status=status.HTTP_404_NOT_FOUND
            )

        return Response(
            {
                'success': True,
                'message': 'Document retrieved successfully.',
                'data': serialize_document(document)
            },
            status=status.HTTP_200_OK
        )

    def patch(self, request, document_type, document_id):
        """
        Partially update an existing MongoDB document.
        """

        # Prevent unauthorized deletion of stored AI results.
        if document_type in ('ai_recommendations', 'ml_results'):
            return Response(
                {
                    'success': False,
                    'message': 'Direct modification of AI results is not allowed.'
                },
                status=status.HTTP_403_FORBIDDEN
            )

        # Validate that the requested document type is supported.
        if document_type not in COLLECTIONS:
            return Response(
                {
                    'success': False,
                    'message': 'Invalid document type.'
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            object_id = ObjectId(document_id)
        except InvalidId:
            return Response(
                {
                    'success': False,
                    'message': 'Invalid document ID.'
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        
        serializer = FlexibleDocumentUpdateSerializer(
            data = request.data
        )

        if not serializer.is_valid():
            return Response(
                {
                    'success': False,
                    'message': 'Validation error.',
                    'errors': serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        document = serializer.validated_data['document']

        # Validate user_id as UUID when it is updated in document types associated with Kora users.
        if(
            document_type in ['ai_recommendations', 'ml_results']
            and 'user_id' in document
        ):
            uuid_field = serializers.UUIDField()

            try:
                document['user_id'] = uuid_field.run_validation(
                    document['user_id']
                )
            except serializers.ValidationError:
                return Response(
                    {
                        'success': False,
                        'message': 'Validation error.',
                        'errors': {
                            'document': {
                                'user_id': ['Must be a valid UUID.']
                            }
                        },
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

        collection = COLLECTIONS[document_type]

        # Update only the received fields without replacing the complete MongoDB document.
        try:
            result = collection.update_one(
                {'_id': object_id},
                {'$set': document}
            )
        except PyMongoError:
            return Response(
                {
                    'success': False,
                    'message': 'Database persistence error.',
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        if result.matched_count == 0:
            return Response(
                {
                    'success': False,
                    'message': 'Document not found.',
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            updated_document = collection.find_one(
                {'_id': object_id}
            )
        except PyMongoError:
            return Response(
                {
                    'success': False,
                    'message': 'Database persistence error.',
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                'success': True,
                'message': 'Document updated successfully.',
                'data': serialize_document(updated_document)
            },
            status=status.HTTP_200_OK,
        )

    def delete(self, request, document_type, document_id):
        """
        Delete an existing MongoDB document by its ID.
        """

        # Prevent unauthorized deletion of stored AI results.
        if document_type in ('ai_recommendations', 'ml_results'):
            return Response(
                {
                    'success': False,
                    'message': 'Direct deletion of AI results is not allowed.'
                },
                status=status.HTTP_403_FORBIDDEN
            )

        # Validate that the requested document type is supported.
        if document_type not in COLLECTIONS:
            return Response(
                {
                    'success': False,
                    'message': 'Invalid document type.',
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            object_id = ObjectId(document_id)
        except InvalidId:
            return Response(
                {
                    'success': False,
                    'message': 'Invalid document ID.'
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        collection = COLLECTIONS[document_type]

        # Delete the document that matches the provided MongoDB ObjectId.
        try:
            result = collection.delete_one(
                {'_id': object_id}
            )
        except PyMongoError:
            return Response(
                {
                    'success': False,
                    'message': 'Database persistence error.',
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        if result.deleted_count == 0:
            return Response(
                {
                    'success': False,
                    'message': 'Document not found.',
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            {
                'success': True,
                'message': 'Document deleted successfully.',
            },
            status=status.HTTP_200_OK,
        )

class IdentityEventView(APIView):
    """
    API endpoint used to receive identity events and store them
    in the logs MongoDB collection.
    """

    def post(self, request):

        # Validate internal service authentication.
        auth_header = request.headers.get('Authorization', '')
        expected_token = f'Bearer {settings.UNSTRUCTURED_DATA_SERVICE_TOKEN}'

        if not secrets.compare_digest(auth_header, expected_token):
            return Response(
                {
                    'success': False,
                    'message': 'Unauthorized service request.'
                },
                status=status.HTTP_401_UNAUTHORIZED
            )

        # Validate the event received from the identity service.
        serializer = IdentityEventSerializer(data=request.data)

        if not serializer.is_valid():
            return Response(
                {
                    'success': False,
                    'message': 'Validation error.',
                    'errors': serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        validated_data = serializer.validated_data

        # Build the MongoDB log document using the established
        # identity-to-unstructured-data communication contract.
        document = {
            'service': 'svc-identity',
            'level': validated_data['level'],
            'event': validated_data['event'],
            'data': {
                **validated_data['data'],
                'user_id': validated_data['user_id']
            },
            'metadata': validated_data['metadata'],
            'timestamp': datetime.now(timezone.utc),
        }

        # Store the identity event in MongoDB.
        try:
            result = logs_collection.insert_one(document)
        except PyMongoError:
            return Response(
                {
                    'success': False,
                    'message': 'Database persistence error.',
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                'success': True,
                'message': 'Identity event stored successfully.',
                'data': {
                    'id': str(result.inserted_id),
                },
            },
            status=status.HTTP_201_CREATED,
        )


class AIResultQueryView(APIView):
    """
    Retrieve AI results associated with an authenticated user
    and a specific processing request.
    """

    def get(self, request, request_id):
        # Authenticate the calling microservice.
        if not is_authenticated_internal_service(request):
            return Response(
                {
                    'success': False,
                    'message': 'Unauthorized service request.'
                },
                status=status.HTTP_401_UNAUTHORIZED
            )

        # Read the user identifier forwarded by the trusted service.
        user_id = request.headers.get('X-User-ID')

        if not user_id:
            return Response(
                {
                    'success': False,
                    'message': 'Authenticated user identifier is required.'
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # Validate and normalize the user identifier.
        uuid_field = serializers.UUIDField()

        try:
            validated_user_id = uuid_field.run_validation(user_id)
        except serializers.ValidationError:
            return Response(
                {
                    'success': False,
                    'message': 'Invalid authenticated user identifier.'
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # Restrict the database query to the request and its owner.
        query_filter = {
            'request_id': request_id,
            'user_id': validated_user_id
        }

        try:
            recommendations = [
                serialize_document(document)
                for document in ai_recommendations_collection.find(query_filter)
            ]

            ml_results = [
                serialize_document(document)
                for document in ml_results_collection.find(query_filter)
            ]

        except PyMongoError:
            return Response(
                {
                    'success': False,
                    'message': 'Database query error.'
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        # Do not reveal whether a request belongs to another user.
        if not recommendations and not ml_results:
            return Response(
                {
                    'success': False,
                    'message': 'AI results not found.'
                },
                status=status.HTTP_404_NOT_FOUND
            )

        return Response(
            {
                'success': True,
                'message': 'AI results retrieved successfully.',
                'data': {
                    'request_id': request_id,
                    'ai_recommendations': recommendations,
                    'ml_results': ml_results
                }
            },
            status=status.HTTP_200_OK
        )


class AIResultStatusUpdateView(APIView):
    """
    Update the processing status of an authenticated AI request.
    """

    ALLOWED_TRANSITIONS = {
        "pending": {"processing"},
        "processing": {"completed", "failed"},
        "completed": set(),
        "failed": set(),
    }

    def patch(self, request, request_id):
        """
        Update an AI result status while preserving request ownership.
        """

        # Require internal service authentication.
        if not is_authenticated_internal_service(request):
            return Response(
                {
                    "success": False,
                    "message": "Internal service authentication is required."
                },
                status=status.HTTP_401_UNAUTHORIZED
            )

        # Validate the authenticated user identifier.
        uuid_field = serializers.UUIDField()

        try:
            user_id = uuid_field.run_validation(
                request.headers.get("X-User-ID")
            )
        except serializers.ValidationError:
            return Response(
                {
                    "success": False,
                    "message": "Invalid user identifier."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # Validate the status update payload.
        if not isinstance(request.data, dict):
            return Response(
                {
                    "success": False,
                    "message": "Invalid request body."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        document_type = request.data.get("document_type")
        new_status = request.data.get("status")

        if document_type not in ("ai_recommendations", "ml_results"):
            return Response(
                {
                    "success": False,
                    "message": "Invalid AI document type."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        if (
            not isinstance(new_status, str)
            or new_status not in self.ALLOWED_TRANSITIONS
        ):
            return Response(
                {
                    "success": False,
                    "message": "Invalid processing status."
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        # Determine which previous states allow this transition.
        previous_states = [
            current_status
            for current_status, allowed in self.ALLOWED_TRANSITIONS.items()
            if new_status in allowed
        ]

        # Require a generated result when completing a request.
        result_field = (
            "recommendation"
            if document_type == "ai_recommendations"
            else "result"
        )

        # Restrict update attributes according to the processing state.
        allowed_fields = {"document_type", "status"}

        if new_status == "completed":
            allowed_fields.add(result_field)

        # Reject attributes outside the status update contract.
        unexpected_fields = set(request.data) - allowed_fields

        if unexpected_fields:
            return Response(
                {
                    "success": False,
                    "message": "Vadalidation error.",
                    "errors": {
                        field: ["This field is not allowed."]
                        for field in sorted(unexpected_fields)
                    }
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        update_fields = {
            "status": new_status,
            "updated_at": datetime.now(timezone.utc)
        }

        if new_status == "completed":
            generated_result = request.data.get(result_field)

            if document_type == "ai_recommendations":
                valid_result = isinstance(
                    generated_result,
                    (str, dict)
                )
            else:
                valid_result = isinstance(
                    generated_result,
                    dict
                )

            if not valid_result:
                return Response(
                    {
                        "success": False,
                        "message": (
                            f"A valid {result_field} is required "
                            "to complete proccesing."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            update_fields[result_field] = generated_result

        collection = COLLECTIONS[document_type]

        # Preserve both request identity and document ownership.
        query_filter = {
            "request_id": request_id,
            "user_id": user_id
        }

        try:
            # Atomically update only documents in an allowed previous state.
            updated_document = collection.find_one_and_update(
                {
                    **query_filter,
                    "status": {"$in": previous_states}
                },
                {
                    "$set": update_fields
                },
                return_document=ReturnDocument.AFTER
            )

            if updated_document is None:
                existing_document = collection.find_one(query_filter)

                if existing_document is None:
                    return Response(
                        {
                            "success": False,
                            "message": "AI result not found."
                        },
                        status=status.HTTP_404_NOT_FOUND
                    )

                return Response(
                    {
                        "success": False,
                        "message": "Invalid processing status transition."
                    },
                    status=status.HTTP_409_CONFLICT
                )

        except PyMongoError:
            return Response(
                {
                    "success": False,
                    "message": "Database persistence error."
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        return Response(
            {
                "success": True,
                "message": "Processing status updated successfully.",
                "data": {
                    "request_id": request_id,
                    "document_type": document_type,
                    "status": updated_document["status"]
                }
            },
            status=status.HTTP_200_OK
        )
