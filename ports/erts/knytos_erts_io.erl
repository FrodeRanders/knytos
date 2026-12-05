%% SPDX-License-Identifier: Apache-2.0
%% Native standard-I/O compatibility output. No terminal or input device exists.
-module(knytos_erts_io).
-export([write/3]).

write(Device, Bin, Encoding)
  when (Device =:= stdout orelse Device =:= stderr), is_binary(Bin),
       (Encoding =:= unicode orelse Encoding =:= latin1) ->
    case byte_size(Bin) =< 4096 of
        false -> {error, emsgsize};
        true ->
            case unicode:characters_to_list(Bin, Encoding) of
                Chars when is_list(Chars) ->
                    %% Prepare/validate the complete request before emitting.
                    Records = records(Chars, [], 0, []),
                    try
                        lists:foreach(fun(Body) ->
                            true = erlang:display_string(Device, Body)
                        end, Records),
                        ok
                    catch error:Reason -> {error, {log_write, Reason}} end;
                _ -> {error, eilseq}
            end
    end.

records([], [], 0, Acc) -> lists:reverse(Acc);
records([], Current, _, Acc) -> lists:reverse([encode(Current)|Acc]);
records([$\n|Rest], Current, _, Acc) ->
    records(Rest, [], 0, [encode(Current)|Acc]);
records([C|Rest], Current, Size, Acc) ->
    {Part, Bytes} = part(C),
    case Size + Bytes =< 128 of
        true -> records(Rest, [Part|Current], Size + Bytes, Acc);
        false -> records([C|Rest], [], 0, [encode(Current)|Acc])
    end.

encode(Parts) -> unicode:characters_to_binary(lists:reverse(Parts)).

part($\\) -> {"\\\\", 2};
part(C) when C < 32; C >= 127, C =< 159; C =:= 16#2028; C =:= 16#2029 ->
    Text = "\\u{" ++ integer_to_list(C, 16) ++ "}",
    {Text, length(Text)};
part(C) when C =< 16#7f -> {[C], 1};
part(C) when C =< 16#7ff -> {[C], 2};
part(C) when C =< 16#ffff -> {[C], 3};
part(C) -> {[C], 4}.
