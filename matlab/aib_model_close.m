function json = aib_model_close(modelName)
%AIB_MODEL_CLOSE  Close the model without saving (keeps the user's disk clean).
if nargin < 1 || isempty(modelName)
    error('aib:badArg', 'modelName is required');
end
if bdIsLoaded(modelName)
    close_system(modelName, 0);
end
info = struct('model', modelName, 'closed', true);
json = jsonencode(info);
end
