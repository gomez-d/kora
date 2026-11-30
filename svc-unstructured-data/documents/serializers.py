from rest_framework import serializers
from uuid import UUID

class FlexibleDocumentSerializer(serializers.Serializer):
    """
    Serializer used to validate flexible documents before storing them
    in MongoDB.

    The document_type field determines the target collection, while 
    document accepts a flexible dictionary structure.
    """

    document_type = serializers.ChoiceField(
        choices=[
            'ai_recommendations',
            'ml_results',
            'logs'
        ]
    )

    # Flexible document content stored in MongoDB.
    # Its internal structure may vary depending on the document type.
    document = serializers.DictField()

    def validate(self, attrs):
        """
        Validate fields required by specific document types.

        AI recommendations and ML results must contain a valid UUID
        identifying the related Kora user.
        """

        document_type = attrs['document_type']
        document = attrs['document']

        # Validate the processing status before checking required result fields.
        if document_type in ('ai_recommendations', 'ml_results'):
            if 'status' in document:
                allowed_statuses = {
                    'pending',
                    'processing',
                    'completed',
                    'failed'
                }

                if (
                    not isinstance(document['status'], str)
                    or document['status'] not in allowed_statuses
                ):
                    raise serializers.ValidationError({
                        'document': {
                            'status': ['Invalid processing status.']
                        }
                    })

        # Prevent clients from assigning MongoDB-managed identifiers.
        # MongoDB generates _id automatically when inserting a new document.
        if '_id' in document:
            raise serializers.ValidationError(
                {
                    'document': {
                        '_id': ['The _id field cannot be provided.']
                    }
                }
            )

        # Restrict fields accepted in new AI processing requests.
        if (
            document_type in ('ai_recommendations', 'ml_results')
            and document.get('status') == 'pending'
        ):
            allowed_fields = {
                'request_id',
                'user_id',
                'processing_type',
                'model',
                'status',
                'input_context',
                'metadata'
            }

            unexpected_fields = set(document) - allowed_fields

            if unexpected_fields:
                raise serializers.ValidationError({
                    'document': {
                        field: ['This field is not allowed in a pending request.']
                        for field in sorted(unexpected_fields)
                    }
                })

        # Validate the internal contract of new AI processing requests.
        if (
            document_type in ('ai_recommendations', 'ml_results')
            and document.get('status') == 'pending'
        ):
            expected_values = {
                'ai_recommendations': {
                    'processing_type': 'llm_recommendation',
                    'source': 'text'
                },
                'ml_results': {
                    'processing_type': 'food_identification',
                    'source': 'image'
                }
            }

            expected = expected_values[document_type]
            errors = {}

            if document.get('processing_type') != expected['processing_type']:
                errors['processing_type'] = [
                    'Invalid processing type for this document.'
                ]

            input_context = document.get('input_context')

            if (
                not isinstance(input_context, dict)
                or input_context.get('source') != expected['source']
            ):
                errors['input_context'] = [
                    'Invalid input source for this document.'
                ]

            metadata = document.get('metadata')

            if (
                not isinstance(metadata, dict)
                or metadata.get('service') != 'svc-ai'
            ):
                errors['metadata'] = [
                    'Invalid service metadata.'
                ]

            if errors:
                raise serializers.ValidationError({
                    'document': errors
                })

        required_fields = {
            'ai_recommendations': [
                'user_id',
                'model',
                'input_context',
                'recommendation',
            ],
            'ml_results': [
                'user_id',
                'model',
                'input_context',
                'result',
            ],
            'logs': [
                'service',
                'level',
                'event',
                'data',
            ],
        }

        # Allow processing documents to exist before a result is generated.
        processing_status = document.get('status')
        if (
            document_type in ['ai_recommendations', 'ml_results']
            and processing_status in ['pending', 'processing', 'failed']
        ):
            required_fields[document_type] = [
                field
                for field in required_fields[document_type]
                if field not in ['recommendation', 'result']
            ]

        
        # Require request identifiers for lifecycle-managed AI documents.
        if document_type in ('ai_recommendations', 'ml_results'):
            processing_status = document.get('status')

            if processing_status in ('pending', 'processing', 'failed'):
                if 'request_id' not in document:
                    raise serializers.ValidationError({
                        'document': {
                            'request_id': [
                                'This field is required for processing requests.'
                            ]
                        }
                    })

        # Validate request identifiers for new AI processing documents.
        if document_type in ('ai_recommendations', 'ml_results'):
            request_id = document.get('request_id')

            # Validate explicitly provided identifiers, including null values.
            if 'request_id' in document:
                if not isinstance(request_id, str) or not request_id.strip():
                    raise serializers.ValidationError({
                        'document': {
                            'request_id': ['Must be a non-empty UUID string.']
                        }
                    })

                # Validate UUID format for lifecycle-managed requests.
                if document.get('status') in (
                    'pending',
                    'processing',
                    'failed'
                ):
                    try:
                        UUID(request_id)
                    except ValueError:
                        raise serializers.ValidationError({
                            'document': {
                                'request_id': ['Must be a valid UUID.']
                            }
                        })

        # Validate required fields for the selected document type.
        missing_fields = [
            field
            for field in required_fields[document_type]
            if field not in document
        ]

        if missing_fields:
            errors = {
                field: ['This field is required.']
                for field in missing_fields
            }

            raise serializers.ValidationError(
                {
                    'document': errors
                }
            )

        # Validate user_id as UUID for documents related to Kora users.
        if document_type in ['ai_recommendations', 'ml_results']:
            uuid_field = serializers.UUIDField()

            try:
                document['user_id'] = uuid_field.run_validation(
                    document['user_id']
                )
            except serializers.ValidationError:
                raise serializers.ValidationError(
                    {
                        'document': {
                            'user_id': ['Must be a valid UUID.']
                        }
                    }
                )

        # Validate minimum field types while preserving flexible content.
        self.__validate_field_types(document_type, document)

        return attrs

    def __validate_field_types(self, document_type, document):
        """
        Validate only the minimum expected data types for each document
        type while allowing additional flexible fields.
        """
        errors = {}

        if document_type in ['ai_recommendations', 'ml_results']:
            if not isinstance(document['model'], str):
                errors['model'] = ['Must be a string.']

            if not isinstance(document['input_context'], dict):
                errors['input_context'] = ['Must be an object.']

            # Validate common AI processing attributes when provided.
            # Keep them optional to support existing flexible documents.
            optional_string_fields = [
                'request_id',
                'processing_type',
                'status'
            ]

            for field in optional_string_fields:
                if field in document and not isinstance(document[field], str):
                    errors[field] = ['Must be a string.']

        if document_type == 'ai_recommendations':
            if (
                'recommendation' in document
                and not isinstance(document['recommendation'], (str, dict))
            ):
                errors['recommendation'] = [
                    'Must be a string or an object.'
                ]

        if document_type == 'ml_results':
            if (
                'result' in document
                and not isinstance(document['result'], dict)
            ):
                errors['result'] = ['Must be an object.']

        if document_type == 'logs':
            if not isinstance(document['service'], str):
                errors['service'] = ['Must be a string.']

            if not isinstance(document['level'], str):
                errors['level'] = ['Must be a string.']

            if not isinstance(document['event'], str):
                errors['event'] = ['Must be a string.']

            if not isinstance(document['data'], dict):
                errors['data'] = ['Must be an object.']

        if 'metadata' in document and not isinstance(
            document['metadata'],
            dict
        ):
            errors['metadata'] = ['Must be an object.']

        if errors:
            raise serializers.ValidationError(
                {
                    'document': errors
                }
            )

class FlexibleDocumentUpdateSerializer(serializers.Serializer):
    """
    Serializer used to validate partial update for flexible MongoDB documents.
    """

    # Flexible fields that will be updated in the existing document.
    document = serializers.DictField()

    def validate_document(self, value):
        """
        Prevent modification of fields managed internally by MongoDB or by the service.
        """
        if '_id' in value:
            raise serializers.ValidationError(
                'The _id field cannot be modified.'
            )

        return value

class IdentityEventSerializer(serializers.Serializer):
    """
    Serializer used to validate identity events received from
    the identity microservice.
    """

    user_id = serializers.UUIDField(
        required=False,
        allow_null=True
    )
    event = serializers.CharField()
    level = serializers.CharField()
    data = serializers.DictField(required=False)
    metadata = serializers.DictField(required=False)

    def validate(self, attrs):
        """
        Validate the minimum structure required for identity events.
        """
        attrs.setdefault('data', {})
        attrs.setdefault('metadata', {})

        return attrs

    def validate_data(self, value):
        sensitive_fields = {
            'password',
            'token',
            'access_token',
            'refresh_token',
            'authorization',
            'secret'
        }

        for key in value:
            if key.lower() in sensitive_fields:
                raise serializers.ValidationError(
                    "Sensitive information cannot be logged."
                )

        return value

    def validate_metadata(self, value):
        return self.validate_data(value)
